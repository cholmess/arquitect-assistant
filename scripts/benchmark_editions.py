"""Seeded native-PDF fixture for bounded revision and explicit-reference coverage.
Not an expert benchmark: synthetic sheets and labels deliberately match the extractor.
"""
import json
import sys
from pathlib import Path
from time import perf_counter

import fitz

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from app.core.coordination import Document
from app.core.coordination_editions import compare_editions

DISCIPLINES = {'ARQ':'arquitectura', 'ELE':'electricidad','SAN':'alcantarillado','RES':'residuos'}
N = 12
PLANTED = {'ARQ-103', 'ARQ-106', 'ARQ-109', 'ELE-104', 'SAN-108','RES-110'}


def make_package(revised):
    package = []
    for prefix, discipline in DISCIPLINES.items():
        with fitz.open() as pdf:
            for n in (range(N, 0, -1) if revised else range(1, N+1)):
                code = f'{prefix}-{100+n}'
                page = pdf.new_page(width=900, height=650)
                page.insert_text((35,35), f'PLANO: {code}', fontsize=13)
                page.insert_text((35,55), 'REV: A', fontsize=12)
                if prefix != 'ARQ':
                    page.insert_text((35,75),f'VER PLANO ARQ-{100+n}',fontsize=12)
                # Synthetic geometry signal: no interpretation as a construction design.
                offset = 17 if revised and code in PLANTED else 0
                page.draw_rect(fitz.Rect(100,120,530+offset,420),color=(0,0,0),width=2)
                for y in range(170,400,50):
                    page.draw_line((120,y),(500,y),color=(0,0,0),width=1)
            package.append(Document(f'{prefix}-{"B" if revised else "A"}.pdf',discipline,pdf.tobytes()))
    return package


def metrics(predicted, expected):
    tp = len(predicted & expected)
    return {'tp':tp,'fp':len(predicted-expected),'fn':len(expected-predicted),
            'precision':tp / len(predicted) if predicted else None,
            'recall':tp / len(expected) if expected else None}


def main():
    old, new = make_package(False), make_package(True)
    start = perf_counter()
    result = compare_editions(old,new,list(DISCIPLINES.values()))
    elapsed = perf_counter() - start
    predicted = {c['sheet_code'] for c in result['changes'] if c['status']=='difference_detected'}
    expected_refs = {(f'{prefix}-{n}',f'ARQ-{n}') for prefix in ('ELE','SAN','RES') for n in (103,106,109)}
    actual_refs = {(r['referencing_sheet']['effective_sheet_code'],r['target_sheet']) for r in result['reference_review_queue']}
    out = {'fixture':'synthetic native PDF, reordered pages, renamed file containers, geometry changes only',
           'pages_per_edition':4*N,'runtime_seconds':round(elapsed,3), 'change_detection':metrics(predicted,PLANTED),
           'explicit_reference_queue':metrics(actual_refs,expected_refs),
           'limitations':'No expert timing baseline, no true design semantics, no CAD/BIM, no scans or unknown label formats; no real-world precision/recall claim.'}
    print(json.dumps(out,indent=2))
    assert predicted==PLANTED and actual_refs==expected_refs


if __name__=='__main__':
    main()
