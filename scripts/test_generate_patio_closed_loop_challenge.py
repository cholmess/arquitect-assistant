"""Lightweight tests of the author generator only; no product execution."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from openpyxl import load_workbook
from docx import Document
import generate_patio_closed_loop_challenge as author

class TestSyntheticAuthor(unittest.TestCase):
    def test_two_generations_and_exact_source_transition(self):
        with tempfile.TemporaryDirectory() as d:
            a,b=Path(d)/'one',Path(d)/'two'
            author.main(a);author.main(b)
            files=lambda root:{str(p.relative_to(root)):p.read_bytes() for p in root.rglob('*') if p.is_file()}
            self.assertEqual(files(a),files(b))
            self.assertEqual(len(files(a)),16)
            self.assertEqual((a/'AB/modelo-vigente.ifc').read_bytes(),(a/'BC/modelo-anterior.ifc').read_bytes())
            for stage in ('AB','BC'):
                x=a/stage
                prior=(x/'modelo-anterior.ifc').read_bytes().splitlines()
                current=(x/'modelo-vigente.ifc').read_bytes().splitlines()
                self.assertEqual(len(prior),len(current))
                self.assertEqual([r.split(b'=')[0] for r,s in zip(prior,current) if r!=s],[b'#270',b'#282'])
                self.assertEqual(load_workbook(x/'cuadro.xlsx')['Equipos']['B3'].value,Document(x/'especificacion.docx').tables[0].cell(3,1).text)
            with self.assertRaises(FileExistsError):author.main(a)
            self.assertEqual(files(a),files(b))

    def test_changed_public_source_abstains_before_output(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)/'base';base.mkdir();out=Path(d)/'out'
            (base/'demo-patio-floor.ifc').write_bytes(b'not the pinned fixture')
            (base/'demo-patio-paper.dxf').write_bytes((author.BASE/'demo-patio-paper.dxf').read_bytes())
            with patch.object(author,'BASE',base):
                with self.assertRaisesRegex(ValueError,'Pinned fictional'):author.main(out)
            self.assertFalse(out.exists())

if __name__=='__main__':unittest.main()
