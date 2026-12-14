"""
CSE 304 Assignment 5
Authors: Christopher Guayara (cguayara  112881441), Kushagra Taneja (kutaneja 116646299)

Main program: parse, type check, generate abstract machine code, and write it
to <input base name>.ami next to the input file.
"""
import os
import sys
import ply.lex as lex
import ply.yacc as yacc

import decaf_lexer
import decaf_parser
import decaf_ast
import decaf_typecheck
import decaf_codegen


def error(msg):
    print(msg)
    sys.exit(1)


def main():
    if len(sys.argv) != 2:
        error("usage: python3 decaf_compiler.py <input_file>")

    filename = sys.argv[1]
    try:
        with open(filename) as f:
            text = f.read()
    except OSError as e:
        error(f"could not open file {filename}: {e}")

    decaf_ast.reset_tables()
    decaf_parser.source_text = text

    flexer = lex.lex(module=decaf_lexer)
    decaf_parser.lexer = flexer
    fparser = yacc.yacc(module=decaf_parser, debug=False, write_tables=False,
                        errorlog=yacc.NullLogger())
    fparser.parse(text, lexer=flexer, tracking=True)

    type_errors = decaf_typecheck.check_program()
    if type_errors:
        error('\n'.join(type_errors))

    try:
        program = decaf_codegen.generate_program()
    except decaf_codegen.CodegenError as e:
        error(f"Code generation error: {e}")

    out_path = os.path.splitext(filename)[0] + '.ami'
    try:
        program.write(out_path)
    except OSError as e:
        error(f"could not write {out_path}: {e}")
    print(f"Wrote {out_path}")


if __name__ == "__main__":
    main()
