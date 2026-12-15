from app import start, resume, Request, ROOT
from render import export
if __name__ == '__main__':
    for label, role, place in [('clear', 'Product Manager', 'San Francisco'), ('ambiguous', 'Engineer', 'New York City')]:
        out = start(Request(role=role, location=place), True)
        if label == 'ambiguous':
            assert out['kind'] == 'clarify'
            out = resume(out['thread'], dict(role='Software Engineer'))
        b = out['brief']
        export(b, ROOT / 'samples' / label)
        print(label, b['metrics'])
