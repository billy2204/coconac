"""Check lineage, physical grouping and bootstrap reproducibility."""
import csv
import importlib.util
import json
import io
from pathlib import Path
import tempfile
import unittest

import numpy as np

BASE = Path(__file__).resolve().parents[1]
DATA = BASE / 'datasets' / 'coconut27'
spec = importlib.util.spec_from_file_location('build_coconut27', BASE / 'scripts' / 'build_coconut27.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class Coconut27Tests(unittest.TestCase):
    def test_all_copies_preserve_features_labels_and_physical_group(self):
        with np.load(DATA / 'features.npz', allow_pickle=False) as data, np.load(
                DATA / 'source' / 'observed_logmel.npz', allow_pickle=False) as source:
            indices = data['source_index']
            np.testing.assert_array_equal(data['logmel'], source['logmel'][indices])
            np.testing.assert_array_equal(data['label'], source['label'][indices])
            np.testing.assert_array_equal(data['group'], source['group'][indices])
            self.assertEqual(len(data['logmel']), 540)
            self.assertEqual(len(np.unique(data['group'])), 7)
            self.assertEqual(len(np.unique(data['sample_group'])), 27)
            np.testing.assert_array_equal(indices[~data['is_synthetic']], np.arange(140))
            self.assertEqual(int(data['is_synthetic'].sum()), 400)
            self.assertEqual(int((data['label'] == 0).sum()), 280)
            self.assertEqual(int((data['label'] == 2).sum()), 260)
            rows = list(csv.DictReader(io.StringIO((DATA / 'taps.csv').read_text())))
            self.assertEqual(len(rows), 540)
            for i, row in enumerate(rows):
                self.assertEqual(row['feature_sha256'], builder.digest(data['logmel'][i]))
                self.assertEqual(row['split_group_id'], str(data['group'][i]))
                self.assertEqual(row['is_synthetic'], str(int(data['is_synthetic'][i])))

    def test_reproduce_archive_and_lineage_with_default_seed(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            builder.build(DATA / 'source', out)
            for name in ('features.npz', 'taps.csv', 'groups.csv', 'summary.json'):
                self.assertEqual((DATA / name).read_bytes(), (out / name).read_bytes(), name)
            summary = json.loads((out / 'summary.json').read_text())
            self.assertEqual(summary['independent_measured_coconuts'], 7)
            self.assertIsNone(summary['performance_metrics'])


if __name__ == '__main__':
    unittest.main()
