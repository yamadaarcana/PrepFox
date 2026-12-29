"""SAP-C03 hierarchy. Summaries are paraphrases, not official exam questions."""
from pathlib import Path
BASE = 'https://docs.aws.amazon.com/aws-certification/latest/solutions-architect-professional-03/'
EXAM_URL = BASE + 'solutions-architect-professional-03.html'
EXAM_DESCRIPTION = 'Demonstrate advanced AWS architectural expertise by designing optimized solutions grounded in the Well-Architected Framework, including complex multi-account environments.'

def load_syllabus(path=None):
    domains = []
    for line in Path(path or Path(__file__).with_name('syllabus.txt')).read_text().splitlines():
        if not line.strip() or line.startswith('#'): continue
        fields = line.split('|')
        if fields[0] == 'D':
            _, ident, title, weight, description = fields
            domain = dict(id=ident, title=title, weight=int(weight), description=description, tasks=[], url=BASE+f'solutions-architect-professional-03-domain{ident}.html')
            domains.append(domain)
        elif fields[0] == 'T':
            _, ident, title, description = fields
            task = dict(id=ident,title=title,description=description,skills=[],url=domain['url']+f'#solutions-architect-professional-03-domain{domain["id"]}-task{ident.split(".")[1]}')
            domain['tasks'].append(task)
        else:
            title, description = fields
            task['skills'].append(dict(id=f'{task["id"]}.{len(task["skills"])+1}',title=title,description=description,url=task['url']))
    return domains

DOMAINS = load_syllabus()
SKILLS = {s['id']: s for d in DOMAINS for t in d['tasks'] for s in t['skills']}

def skill_ids(prefix=''):
    return [key for key in SKILLS if not prefix or key == prefix or key.startswith(prefix+'.')]
