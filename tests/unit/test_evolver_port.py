"""Test translation semantics without distributing Tony Mitton's source or DNA."""

from types import SimpleNamespace

import pytest
from scripts.evolver_port.compiler import Compiler, Expression, parse_modules
from scripts.evolver_port.runtime import Array, Engine, Ref, Single, VBRng, binary, builtin


def compile_fixture(source: str) -> Engine:
    declarations, procedures = parse_modules({"fixture.bas": source})
    code, _ = Compiler(declarations, procedures).compile()
    namespace = {}
    exec(compile(code, "fixture.py", "exec"), namespace)
    return Engine(SimpleNamespace(**namespace), {})


def test_byref_and_parenthesized_temporary():
    engine = compile_fixture("""Public total As Integer
Public Sub Bump(value As Integer)
 value = value + 1
End Sub
Public Sub Main()
 total = 7
 Call Bump(total)
 Call Bump((total))
End Sub
""")
    engine.call("main")
    assert engine.globals["total"].value == 8


def test_numeric_conversion_array_bounds_and_nonshortcircuit():
    ref = Ref("integer")
    ref.set(2.5)
    assert ref.value == 2
    ref.set(3.5)
    assert ref.value == 4
    ref.set(True)
    assert ref.value == -1
    with pytest.raises(OverflowError):
        ref.set(32768)
    array = Array("string", [(1, 2), (0, 1)])
    assert array.ref([1, 0]).value == ""
    with pytest.raises(KeyError):
        array.ref([0, 0])
    assert binary("&", 12, "gold") == "12gold"
    assert binary("and", 6, 3) == 2


def test_for_limit_once_and_counter_after_loop():
    engine = compile_fixture("""Public answer As Integer
Public Sub Main()
 Dim i As Integer
 Dim n As Integer
 n = 3
 For i = 1 To n
   n = 0
 Next i
 answer = i
End Sub
""")
    engine.call("main")
    assert engine.globals["answer"].value == 4


def test_conditions_select_exit_and_string_comment_lexing():
    engine = compile_fixture("""Public Function Pick(n As Integer) As String
 Dim i As Integer
 Pick = "a'b" ' apostrophe inside string is retained
 For i = 3 To 1 Step -1
  Select Case n
   Case Is < 0
    Pick = "negative"
    Exit Function
   Case 2, 4
    If n = 2 And Not False Then
      Pick = Pick & CStr(i)
    ElseIf n = 4 Then
      Pick = "four"
    End If
   Case Else
    Pick = "other"
  End Select
 Next i
End Function
""")
    assert engine.call("pick", -1) == "negative"
    assert engine.call("pick", 2) == "a'b321"
    assert engine.call("pick", 4) == "four"
    assert engine.call("pick", 7) == "other"


def test_unknown_syntax_does_not_silently_fallback():
    with pytest.raises(ValueError, match="Unsupported statement"):
        compile_fixture("Public Sub Main()\nGoTo Missing\nEnd Sub")
    with pytest.raises(ValueError, match="Unknown identifier"):
        Expression("unknown(1)", set(), set(), None).complete()


def test_strings_and_single_rng():
    assert builtin("mid", ["abcdef", 3, 2]) == "cd"
    assert builtin("right", ["abc", 0]) == ""
    assert builtin("instr", [1, "aBc", "B", 1]) == 2
    assert builtin("val", ["12tail"]) == 12
    assert builtin("chr", [65.0]) == "A"
    assert isinstance(binary("*", Single(0.75), 7), Single)
    first, second = VBRng(0), VBRng(0)
    assert [first.random() for _ in range(20)] == [second.random() for _ in range(20)]
    assert VBRng(0).random() != VBRng(1).random()
    # Independently obtained from Microsoft.VisualBasic.VBMath after Rnd(-1).
    rng = VBRng(0)
    expected = [0.035845816, 0.08635235, 0.1642639, 0.17973578, 0.5732005]
    assert [rng.random() for _ in expected] == [Single(value) for value in expected]


def test_worksheet_storage_and_while_guard():
    engine = compile_fixture("""Public Sub Main()
 Dim i As Integer
 i = 0
 With Worksheets("Test")
  Do Until i = 3
   i = i + 1
   .Cells(i, 2).Value = i * 2
  Loop
 End With
End Sub
""")
    engine.call("main")
    assert [engine.cells["Test", i, 2].value for i in (1, 2, 3)] == [2, 4, 6]
    engine.iterations = 1_000_000
    with pytest.raises(RuntimeError, match="budget"):
        engine.tick()
