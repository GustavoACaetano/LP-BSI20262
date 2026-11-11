"""Operational contracts with fake CLIs; no Docker, cluster, downloads or VM."""

import hashlib
import io
import os
import shutil
import signal
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]


class OperationsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        shutil.copytree(LAB / "scripts", self.root / "scripts")
        shutil.copytree(LAB / "infra", self.root / "infra")
        self.bin = self.root / ".state" / "bin"
        self.bin.mkdir(parents=True)
        self.calls = self.root / "calls"
        self.env = dict(
            os.environ,
            PATH=str(self.bin) + ":" + os.environ["PATH"],
            CALLS=str(self.calls),
            CONTEXT="kind-agent-trap-lab",
            TOPO=str(self.root / "infra" / "clients.clab.yaml"),
        )
        self.stub(
            "kubectl",
            """
if [[ "$*" == *"config current-context"* ]]; then echo "$CONTEXT"; exit; fi
printf 'kubectl %s\\n' "$*" >> "$CALLS"
if [[ "$*" == *port-forward* ]]; then
  echo 'Forwarding from 127.0.0.1:1234 -> 8080'
  while true; do sleep 0.1; done
fi
""",
        )
        self.stub(
            "docker",
            """
printf 'docker %s\\n' "$*" >> "$CALLS"
if [[ "$*" == *clab-agent-trap-clients* ]]; then
  [[ "${CLIENTS:-absent}" != absent ]] || exit 1
  case "$*" in
    *clab-topo-file*) echo "${OWNER:-$TOPO}" ;;
    *State.Running*) echo true ;;
    *State.Status*) echo 'client: running' ;;
  esac
elif [[ "$*" == *IPAddress* ]]; then echo 172.18.0.2; fi
""",
        )
        self.stub("sudo", '[[ "$1" != -n ]] || exit 0\nexec "$@"\n')
        for name in ("kind", "helm", "containerlab"):
            self.stub(name, f'printf \'{name} %s\\n\' "$*" >> "$CALLS"\n')
        self.addCleanup(self.stop_access)

    def stop_access(self):
        self.run_script("access.sh", "down")

    def stub(self, name, body):
        path = self.bin / name
        path.write_text("#!/bin/bash\nset -eu\n" + body)
        path.chmod(0o755)

    def run_script(self, script, *args):
        return subprocess.run(
            ["bash", str(self.root / "scripts" / script), *args],
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )

    def configure_cluster(self):
        (self.root / ".state" / "kubeconfig").write_text("fake config\n")

    def test_status_reports_clients_without_cluster(self):
        result = self.run_script("inspect.sh", "status")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("make up", result.stderr)
        self.assertIn("clab-agent-trap-clients-client", result.stdout)
        self.assertIn("Interfaces", result.stdout)

    def test_logs_refuse_unexpected_context(self):
        self.configure_cluster()
        self.env["CONTEXT"] = "other-cluster"
        result = self.run_script("inspect.sh", "logs")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("recusada", result.stderr)
        self.assertFalse(self.calls.exists())

    def test_logs_use_isolated_kubeconfig_and_bounded_reads(self):
        self.configure_cluster()
        self.assertEqual(self.run_script("inspect.sh", "logs").returncode, 0)
        call = self.calls.read_text()
        self.assertIn(f"--kubeconfig {self.root}/.state/kubeconfig", call)
        self.assertIn("--request-timeout=10s", call)
        self.assertIn("logs deployment/trap --tail=100", call)

    def test_access_manages_all_loopback_forwards_idempotently(self):
        self.configure_cluster()
        for _ in range(2):
            result = self.run_script("access.sh", "up")
            self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.calls.read_text().splitlines()
        self.assertEqual(len(calls), 4)
        self.assertNotIn("18080", "\n".join(calls))
        self.assertIn("via NodePort kind", self.run_script("access.sh", "status").stdout)
        for call in calls:
            self.assertIn("--address=127.0.0.1", call)
            self.assertIn(str(self.root / ".state" / "kubeconfig"), call)
        self.assertIn("ativo", self.run_script("access.sh", "status").stdout)
        self.assertEqual(self.run_script("access.sh", "down").returncode, 0)
        self.assertNotIn("ativo", self.run_script("access.sh", "status").stdout)

    def test_access_down_does_not_kill_unrelated_or_reused_pid(self):
        process = subprocess.Popen(["sleep", "30"])
        self.addCleanup(process.wait)
        self.addCleanup(process.terminate)
        access = self.root / ".state" / "access"
        access.mkdir()
        stat = Path(f"/proc/{process.pid}/stat").read_text().split()[21]
        digest = hashlib.sha256(Path(f"/proc/{process.pid}/cmdline").read_bytes()).hexdigest()
        (access / "grafana.pid").write_text(f"{process.pid} {stat} {digest}\n")
        self.assertEqual(self.run_script("access.sh", "down").returncode, 0)
        self.assertIsNone(process.poll())

    def test_access_reports_failed_binding(self):
        self.configure_cluster()
        self.stub(
            "kubectl",
            """
if [[ "$*" == *"config current-context"* ]]; then echo "$CONTEXT"; else exit 1; fi
""",
        )
        result = self.run_script("access.sh", "up")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Falha no acesso grafana", result.stderr)
        self.assertFalse((self.root / ".state" / "access" / "grafana.pid").exists())

    def test_local_doctor_explains_missing_python(self):
        self.env["PYTHON"] = str(self.root / "missing-python")
        result = self.run_script("doctor.sh", "local")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("make setup", result.stderr)

    def test_up_refuses_cluster_without_kubeconfig_before_mutation(self):
        self.stub("kind", "echo agent-trap-lab\n")
        result = self.run_script("up.sh")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("recusará", result.stderr)
        self.assertFalse((self.root / ".state" / "node-data").exists())
        self.assertNotIn("containerlab deploy", self.calls.read_text())

    def test_up_requires_containerlab_before_mutation(self):
        # A failing sudo preflight is also a failure to provide usable containerlab.
        self.stub("sudo", "exit 1\n")
        self.env["PATH"] = str(self.bin) + ":/usr/bin:/bin"
        if os.geteuid() == 0:
            self.skipTest("Root does not need sudo preflight")
        result = self.run_script("up.sh")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("sudo -v", result.stderr)
        self.assertFalse((self.root / ".state" / "node-data").exists())

    def test_cluster_doctor_reports_kind_failure(self):
        self.stub("kind", "exit 1\n")
        result = self.run_script("doctor.sh", "cluster")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("listar clusters", result.stderr)

    def test_topology_accepts_containerlab_on_path(self):
        self.configure_cluster()
        other = self.root / "other-bin"
        other.mkdir()
        (self.bin / "containerlab").rename(other / "containerlab")
        self.env["PATH"] = str(other) + ":" + os.environ["PATH"]
        result = self.run_script("topology.sh", "up")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("containerlab deploy --topo", self.calls.read_text())

    def test_existing_topology_is_reused_and_experiment_uses_both_clients(self):
        self.configure_cluster()
        self.env["CLIENTS"] = "running"
        for action in ("up", "test"):
            result = self.run_script("topology.sh", action)
            self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.calls.read_text()
        self.assertNotIn("containerlab deploy", calls)
        self.assertIn("docker exec clab-agent-trap-clients-client python /smoke.py", calls)
        self.assertIn("docker exec clab-agent-trap-clients-reference python /smoke.py", calls)
        self.assertIn("http://172.18.0.2:30080", calls)

    def test_down_refuses_foreign_topology_before_cluster_deletion(self):
        self.configure_cluster()
        self.env.update(CLIENTS="running", OWNER="/somebody/else/topology.yaml")
        self.stub("kind", "echo agent-trap-lab\n")
        result = self.run_script("destroy.sh")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("outra topologia", result.stderr)
        self.assertNotIn("containerlab destroy", self.calls.read_text())
        self.assertTrue((self.root / ".state" / "kubeconfig").exists())

    def test_down_removes_topology_then_cluster_but_preserves_data(self):
        self.configure_cluster()
        self.env["CLIENTS"] = "running"
        self.stub(
            "kind",
            """
if [[ "$*" == 'get clusters' ]]; then echo agent-trap-lab
else printf 'kind %s\\n' "$*" >> "$CALLS"; fi
""",
        )
        data = self.root / ".state" / "node-data" / "trap" / "lab.sqlite3"
        data.parent.mkdir(parents=True)
        data.write_text("preserve me")
        result = self.run_script("destroy.sh")
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.calls.read_text()
        self.assertLess(calls.index("containerlab destroy"), calls.index("kind delete cluster"))
        self.assertIn("--keep-mgmt-net", calls)
        self.assertEqual(data.read_text(), "preserve me")
        self.assertFalse((self.root / ".state" / "kubeconfig").exists())

    def test_up_waits_for_cilium_and_crd_before_workloads_and_clients(self):
        self.stub(
            "kind",
            """
printf 'kind %s\\n' "$*" >> "$CALLS"
if [[ "$*" == 'create cluster'* ]]; then
  while [[ "$1" != --kubeconfig ]]; do shift; done
  echo fake > "$2"
fi
""",
        )
        result = self.run_script("up.sh")
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.calls.read_text()
        crd = calls.index("wait --for=condition=Established")
        self.assertLess(calls.index("rollout status daemonset/cilium"), crd)
        self.assertLess(crd, calls.index("apply -f"))
        self.assertLess(
            calls.index("rollout status deployment/grafana"), calls.index("containerlab deploy")
        )

    def test_invalid_actions_do_not_contact_cluster(self):
        for script in ("inspect.sh", "access.sh", "topology.sh"):
            self.assertEqual(self.run_script(script, "delete").returncode, 2)
        self.assertFalse(self.calls.exists())

    def prepare_downloads(self, corrupt_containerlab=False):
        fixtures = self.root / "downloads"
        fixtures.mkdir()
        self.env["DOWNLOADS"] = str(fixtures)
        binary = b"#!/bin/sh\nexit 0\n"
        for filename in ("kind-linux-amd64", "kubectl"):
            (fixtures / filename).write_bytes(binary)
            suffix = ".sha256sum" if filename.startswith("kind") else ".sha256"
            (fixtures / (filename + suffix)).write_text(hashlib.sha256(binary).hexdigest())
        archives = {
            "helm-v3.19.0-linux-amd64.tar.gz": "linux-amd64/helm",
            "hubble-linux-amd64.tar.gz": "hubble",
            "containerlab_0.81.1_linux_amd64.tar.gz": "containerlab",
        }
        for filename, member in archives.items():
            archive = fixtures / filename
            with tarfile.open(archive, "w:gz") as stream:
                info = tarfile.TarInfo(member)
                info.size = len(binary)
                stream.addfile(info, io.BytesIO(binary))
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            if filename.startswith("containerlab"):
                if corrupt_containerlab:
                    digest = "0" * 64
                (fixtures / "checksums.txt").write_text(
                    "f" * 64 + "  other-release.tar.gz\n" + digest + "  " + filename + "\n"
                )
            else:
                (fixtures / (filename + ".sha256sum")).write_text(digest)
        self.stub("uname", 'if [[ "$1" == -s ]]; then echo Linux; else echo x86_64; fi\n')
        self.stub(
            "curl",
            """
while [[ "$1" != https:* ]]; do shift; done
filename="${1##*/}"
while [[ "$1" != -o ]]; do shift; done
cp "$DOWNLOADS/$filename" "$2"
""",
        )
        (self.bin / "containerlab").unlink()

    def test_tools_verify_official_containerlab_filename_before_install(self):
        self.prepare_downloads()
        result = self.run_script("tools.sh")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(os.access(self.bin / "containerlab", os.X_OK))

    def test_tools_refuse_containerlab_checksum_mismatch(self):
        self.prepare_downloads(corrupt_containerlab=True)
        result = self.run_script("tools.sh")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Checksum inválido: containerlab.tar.gz", result.stderr)
        self.assertFalse((self.bin / "containerlab").exists())

    def test_concurrent_access_up_starts_only_one_set_of_forwards(self):
        self.configure_cluster()
        command = ["bash", str(self.root / "scripts" / "access.sh"), "up"]
        processes = [
            subprocess.Popen(command, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            for _ in range(2)
        ]
        for process in processes:
            _, error = process.communicate(timeout=15)
            self.assertEqual(process.returncode, 0, error.decode())
        self.assertEqual(len(self.calls.read_text().splitlines()), 4)

    def test_access_forwards_survive_launcher_process_group_cleanup(self):
        self.configure_cluster()
        launcher = subprocess.Popen(
            ["bash", str(self.root / "scripts" / "access.sh"), "up"],
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        _, error = launcher.communicate(timeout=15)
        self.assertEqual(launcher.returncode, 0, error.decode())
        # Tool runners can clean their process group after the command exits.
        # A managed forward must have its own session and retain its real PID.
        try:
            os.killpg(launcher.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        for record in (self.root / ".state" / "access").glob("*.pid"):
            pid = int(record.read_text().split()[0])
            self.assertEqual(os.getsid(pid), pid)
            self.assertEqual(os.getpgid(pid), pid)
        status = self.run_script("access.sh", "status")
        self.assertEqual(status.returncode, 0, status.stderr)
        self.assertEqual(status.stdout.count(": ativo"), 4)

    def test_access_requires_setsid_before_creating_managed_state(self):
        self.configure_cluster()
        for command in ("bash", "dirname", "nohup"):
            (self.bin / command).symlink_to(shutil.which(command))
        self.env["PATH"] = str(self.bin)
        result = self.run_script("access.sh", "up")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Comando obrigatório ausente: setsid", result.stderr)
        self.assertFalse((self.root / ".state" / "access").exists())
