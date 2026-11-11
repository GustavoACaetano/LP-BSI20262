"""Validate project guidance structure and local links without external effects."""
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]


def check(root=ROOT):
    errors = []
    def require(condition, message):
        if not condition:
            errors.append(message)
    def read(path):
        if not path.is_file():
            errors.append(f'Missing file: {path.relative_to(root)}')
            return ''
        return path.read_text(encoding='utf-8')

    instructions = read(root / 'AGENTS.md')
    alias = read(root / 'AGENT.md')
    learning = root / 'docs/agent-learning.md'
    read(learning)
    require('[AGENTS.md](AGENTS.md)' in alias, 'AGENT.md must point to AGENTS.md')
    files = [root / 'AGENTS.md', root / 'AGENT.md', learning]
    skills = sorted((root / '.agents/skills').glob('*/SKILL.md'))
    require(bool(skills), 'No project skills discovered')
    for path in skills:
        text = read(path)
        relative = path.relative_to(root).as_posix()
        require(relative in instructions, f'Skill missing from AGENTS.md routing: {relative}')
        header = re.match(r'\A---\n(.*?)\n---(?:\n|$)', text, re.S)
        if not header:
            errors.append(f'Missing YAML frontmatter: {relative}')
            continue
        fields = {}
        for line in header.group(1).splitlines():
            match = re.match(r'^(name|description):\s*(.+)$', line)
            if match:
                require(match[1] not in fields, f'Duplicate {match[1]}: {relative}')
                fields[match[1]] = match[2].strip().strip('\"\'')
        name = fields.get('name', '')
        require(bool(re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', name)) and len(name) < 64,
                f'Invalid skill name: {relative}')
        require(name == path.parent.name, f'Skill folder/name mismatch: {relative}')
        require(bool(fields.get('description', '').strip()), f'Missing description: {relative}')
        require(not re.search(r'\b(?:TODO|TBD|PLACEHOLDER)\b', text), f'Unfinished scaffold: {relative}')
        metadata = path.parent / 'agents/openai.yaml'
        if metadata.exists():
            require('$' + name in read(metadata), f'Default prompt must reference ${name}')
        files.append(path)

    for path in files:
        if not path.is_file():
            continue
        text = path.read_text(encoding='utf-8')
        require(text.count('```') % 2 == 0, f'Unclosed code fence: {path.relative_to(root)}')
        for target in re.findall(r'\]\(([^\s)]+)\)', text):
            url = urlsplit(target)
            if url.scheme or not url.path:
                continue
            destination = (path.parent / unquote(url.path)).resolve()
            require(destination.exists(), f'Broken local link in {path.relative_to(root)}: {target}')
    return errors, len(skills)


if __name__ == '__main__':
    problems, count = check()
    if problems:
        print('\n'.join(problems), file=sys.stderr)
        sys.exit(1)
    print(f'PASS: project guidance, {count} skills, metadata and local links')
