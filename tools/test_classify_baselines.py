"""Exercise the flat dependency checks without a kernel or vendor files."""
import unittest
from classify_baselines import DEPS, classify, dependencies, module_order


class DependencyTests(unittest.TestCase):
    def test_independent_reordering(self):
        left = b'a: b c d\nb: d\nc:\nd:\n'
        right = b'd:\nc:\na: c b d\nb: d\n'
        info = classify(DEPS, left, right)
        self.assertTrue(info['same_dependencies'])
        self.assertFalse(info['same_key_order'])
        self.assertEqual(info['reordered_modules'], ['a'])
        for result in info['reverse_order_checks']:
            self.assertFalse(any(result.values()))

    def test_late_prerequisite_with_same_dependencies(self):
        info = classify(DEPS, b'a: b c\nb: c\nc:\n', b'a: c b\nb: c\nc:\n')
        self.assertTrue(info['same_dependencies'])
        self.assertEqual([r['order_violations'] for r in info['reverse_order_checks']], [0, 1])

    def test_missing_duplicate_or_cyclic(self):
        for data, key in [(b'a: b', 'missing_entries'), (b'a: a', 'order_violations'),
                          (b'a: b b\nb:', 'duplicate_dependencies'),
                          (b'a: b\nb: c\nc:', 'omitted_prerequisites')]:
            self.assertEqual(module_order(dependencies(data))[key], 1)
        with self.assertRaises(ValueError):
            dependencies(b'a:\na:')


if __name__ == '__main__':
    unittest.main()
