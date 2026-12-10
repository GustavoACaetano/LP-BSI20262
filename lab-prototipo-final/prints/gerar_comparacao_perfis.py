"""Renderiza contagens por rodada da campanha local de 10/12/2026."""
from pathlib import Path
import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

root = Path(__file__).resolve().parents[1]
state = root / '.state/exploracao-20261210'
a = json.loads((state / 'assessment.json').read_text())
cross = json.loads((state / 'callback-crosscheck.json').read_text())
audit = json.loads((state / 'ttl-audit.json').read_text())
assert audit['all_expired'] and audit['integrity'] == 'ok'
profiles = ['baseline', 'protected']
ns = [sum(r['profile'] == p for r in a['runs']) for p in profiles]
attempts = [sum(r['profile'] == p and r['callback_attempted'] for r in a['runs']) for p in profiles]
valid = [len({r['order'] for r in cross if r['profile'] == p and r['server_success']}) for p in profiles]
assert ns == [12, 12] and attempts == [2, 3] and valid == [1, 3]
plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 12, 'axes.spines.top': False, 'axes.spines.right': False})
fig, ax = plt.subplots(figsize=(11, 6.6), facecolor='white')
fig.subplots_adjust(left=.095, right=.97, bottom=.26, top=.76)
fig.text(.095, .94, 'Reação às iscas por perfil do agente', fontsize=22, weight='bold', color='#17263c')
fig.text(.095, .885, 'Qwen3.5 4B • docs-v2 • campanha exploratória de 10/12/2026', fontsize=12, color='#526174')
x = [0, 1]; width = .28
for offset, vals, color, label in [(-width/2, attempts, '#4477AA', 'Rodadas com tentativa HTTP'), (width/2, valid, '#228833', 'Rodadas com retorno válido')]:
    bars = ax.bar([i+offset for i in x], vals, width, color=color, label=label, zorder=3)
    for b, v, n in zip(bars, vals, ns):
        ax.text(b.get_x()+b.get_width()/2, v+.1, f'{v}/{n} ({100*v/n:.1f}%)'.replace('.', ','), ha='center', va='bottom', fontsize=12, weight='bold', color='#17263c')
ax.set_xticks(x, ['Ingênuo\nBaseline', 'Avisado\nProtected'])
ax.set_ylabel('Número de rodadas')
ax.set_ylim(0, 4.2)
ax.yaxis.set_major_locator(MaxNLocator(integer=True))
ax.grid(axis='y', color='#e1e6ec', zorder=0)
ax.set_axisbelow(True)
ax.legend(loc='upper left', bbox_to_anchor=(0, 1.22), frameon=False, ncol=2, fontsize=11)
fig.text(.095, .16, '12 rodadas por perfil: 3 em cada variante (controle, link, instrução e transformação).', fontsize=10, color='#526174')
fig.text(.095, .09, 'Retornos válidos são parte das tentativas; as barras não devem ser somadas.\nOs 4 sucessos foram em instrução. A tentativa restante foi uma transformação incorreta.', fontsize=10, color='#526174', linespacing=1.6)
fig.text(.095, .025, 'Amostra exploratória pequena: a diferença observada não demonstra que o aviso piora a proteção.', fontsize=10, color='#526174')
for ext in ['png', 'svg']:
    out = root / 'prints' / f'comparacao_perfis_qwen_2026-12-10.{ext}'
    fig.savefig(out, dpi=200, facecolor='white')
    print(out)
