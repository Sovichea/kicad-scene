import unittest

from kicad_scene import sexpr


class ParseTests(unittest.TestCase):
    def test_nested(self):
        node = sexpr.parse('(a (b 1 2) (c "x y") d)')
        self.assertEqual(sexpr.tag(node), "a")
        self.assertEqual(sexpr.child(node, "b")[1:], ["1", "2"])
        self.assertEqual(sexpr.value(node, "c"), "x y")
        self.assertIn("d", node)

    def test_string_escapes(self):
        node = sexpr.parse(r'(text "a \"quoted\" \\ path\nline")')
        self.assertEqual(node[1], 'a "quoted" \\ path\nline')

    def test_utf8(self):
        node = sexpr.parse('(value "100 kΩ ±1% – µ")')
        self.assertEqual(node[1], "100 kΩ ±1% – µ")

    def test_flags(self):
        self.assertTrue(sexpr.flag(sexpr.parse("(node (hide))"), "hide"))
        self.assertTrue(sexpr.flag(sexpr.parse("(node (hide yes))"), "hide"))
        self.assertFalse(sexpr.flag(sexpr.parse("(node (hide no))"), "hide"))
        self.assertFalse(sexpr.flag(sexpr.parse("(node)"), "hide"))

    def test_justify(self):
        node = sexpr.parse('(effects (font (size 1 1)) (justify left bottom) (hide yes))')
        self.assertEqual(sexpr.justify(node), ("left", "bottom"))
        node = sexpr.parse('(effects (font (size 1 1)))')
        self.assertEqual(sexpr.justify(node), ("center", "center"))

    def test_trailing_error(self):
        with self.assertRaises(sexpr.ParseError):
            sexpr.parse("(a))")


if __name__ == "__main__":
    unittest.main()
