CSE 304 Assignment 05, Intermediate Code Generation for Decaf
Authors: Christopher Guayara (cguayara  112881441), Kushagra Taneja (kutaneja 116646299)

FILES
decaf_lexer.py   PLY/lex specification (unchanged from A02/A04). Token list,
                 reserved words, int / simple float / simple string constants,
                 identifiers, operators (including ++ and --), whitespace and
                 // and non-nested /* */ comments. Lexical errors print
                 "Lexical error: ..." with line and column, exit status 1.

decaf_parser.py  PLY/yacc specification (unchanged from A03/A04 apart from the
                 lowercase module names). Builds the AST and the class table,
                 tracks variable scopes, and performs the A03 error checks.

decaf_ast.py     Class table and AST record classes (unchanged from A04): types,
                 fields, constructors, methods, variables, statements and
                 expressions, with the A04 type / resolved-id slots.

decaf_typecheck.py
                 Type checker and name resolver (unchanged from A04). Gives every
                 expression a type and resolves field accesses, method calls and
                 new-object expressions to ids. The code generator relies on
                 these, and on formal_types().

decaf_absmc.py   The abstract machine program: Instr, Label and Comment records,
                 Function (a label plus its body) and Program (all functions plus
                 the .static_data directive). Handles printing: one instruction
                 per line ("opcode arg, arg, arg"), each label on its own line
                 followed by ':', comments after '#', functions separated by
                 blank lines, ".static_data n" last.

decaf_codegen.py Code generator.
                 * Layout: gives every static field an offset from sap (in class
                   table order, public and private alike) and every instance
                   field an offset in its objects (superclass fields first, so a
                   subclass field that reuses a name gets its own cell). Also
                   computes object sizes.
                 * FunctionGen: code for one method or constructor; one handler
                   per kind of statement and expression.
                 * ProgramGen / generate_program(): walks the class table and
                   builds the Program.

decaf_compiler.py
                 Main program. Reads the file named on the command line, parses,
                 type checks, and, if there are no errors, generates code and
                 writes it to a file with the input's base name and a .ami
                 extension, next to the input file. Lexical, syntax, semantic
                 and type errors are reported as in A04 and stop compilation
                 (exit status 1, no .ami written).

USAGE
    python3 decaf_compiler.py program.decaf      (writes program.ami)
    Requires the ply package (pip install ply).

STORAGE AND CALLING CONVENTIONS
- Static method: formals in a0, a1, ...  Instance method and constructor:
  this in a0, formals in a1, a2, ...
- Every local variable gets its own temporary register (t0, t1, ...) and is
  set to 0 (0.0 for float) when its method starts, so no register is ever read
  or saved before it is written. Intermediate values get fresh temporaries
  after those. Temporaries are numbered from t0 again in every function.
- Labels: methods M_<name>_<id>, constructors (initializer functions) C_<id>.
  Generated labels are unique across the program: if_<n>_else / if_<n>_end,
  while_<n>_cond / _end, for_<n>_cond / _update / _end, and_<n>_end,
  or_<n>_end.
- Calls: the actuals are evaluated first. The caller then saves its own argument
  registers and the temporaries that are live across the call (the locals, plus
  values of the current statement that are still pending, such as an operand
  already computed or a field offset; temporaries of earlier statements and of
  finished subexpressions are dead and are not saved), moves the
  actuals into a0, a1, ..., calls, copies a return value out of a0 into a fresh
  temporary, and restores in reverse order. A value that is already in an
  argument register other than its target is first copied to a temporary, so
  that no move overwrites an actual that a later move still needs.
- Return: the value (converted to float if needed) is moved into a0, then ret.
  Every function ends with ret, so a void method or a constructor that falls off
  the end returns.
- new C(args): halloc of the object size (instance fields of C and all its
  superclasses), then a call to C_<id> with the new object in a0 and the
  arguments in a1, ... The object register is saved around the call. A class
  with no declared constructor gets only the halloc.
- Static fields are accessed with hload / hstore on sap plus the field's offset.
  Instance fields use the object's base register plus the field's offset.

TRANSLATION NOTES / DESIGN DECISIONS
- true is 1 and false is 0. null is -1: heap addresses are never negative, while
  0 can be the address of a real object (the first object allocated when
  there are no static fields), so null = 0 would make that object look null.
- Mixed int/float arithmetic and comparisons convert the int side with itof and
  use the f-instructions. Assignments, arguments and return values also get an
  itof when an int goes where a float is declared.
- No equality instruction exists, so a == b is computed as (a >= b) * (a <= b),
  and a != b as 1 minus that. !x is 1 - x, and -x is 0 - x.
- && and || short-circuit: the right operand is evaluated only if needed.
- x++ / x-- (post) return the old value; ++x / --x (pre) return the new one.
  They work on variables and fields, int or float.
- break jumps to the end of the innermost loop; continue jumps to a while's
  condition or a for's update.
- Method calls are bound statically to the resolved method id (Decaf as amended
  has no overriding, since method names are distinct across a hierarchy).
  super.f and super.m() use the current object (a0) with the superclass's
  member.
- In / Out: the abstract machine has no I/O instructions. A call to a built-in
  method is compiled as a normal static call to M_<name>_b<k>, and an empty stub
  (just ret) is emitted for each built-in method the program uses. Built-ins keep
  their negative ids from A04, so user method ids start at 1.
- Float constants are printed in positional notation (0.00001, never 1e-05).
- No jmp is emitted right after a return at the end of an if branch.
- String constants are not supported (as the handout allows); one reaching code
  generation gives "Code generation error: ..." and exit status 1.

TESTS
tests/ has the provided programs and our own versions of the ones not provided
(a05_test04 if-else, 06 for, 07 static method, 09 instance fields, 10 static
method + static field, 11 constructor + instance methods), plus extra_misc
(break/continue, short-circuit, conversions, pre/post ++/--, field layout with
an inherited, shadowed field). We checked every program by running the .ami on
a small simulator of the machine and comparing the final variable values with
the expected ones.
