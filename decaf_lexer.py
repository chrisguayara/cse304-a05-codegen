"""
CSE 304 Assignment 5
Authors: Christopher Guayara (cguayara  112881441), Kushagra Taneja (kutaneja 116646299)
"""
import ply.lex as lex
import sys

reserved_words = {
    'boolean' : 'BOOLEAN',
    'break' : 'BREAK',
    'continue' : 'CONTINUE',
    'class' : 'CLASS',
    'else' : 'ELSE',
    'extends' : 'EXTENDS',
    'false' : 'FALSE',
    'float' : 'FLOAT',
    'for' : 'FOR',
    'if' : 'IF',
    'int' : 'INT',
    'new' : 'NEW',
    'null' : 'NULL',
    'private' : 'PRIVATE',
    'public' : 'PUBLIC',
    'return' : 'RETURN',
    'static' : 'STATIC',
    'string' : 'STRING',
    'super' : 'SUPER',
    'this' : 'THIS',
    'true' : 'TRUE',
    'void' : 'VOID',
    'while' : 'WHILE'
}
tokens = [
    'IDENTIFIER',
    'INT_CONSTANT',
    'FLOAT_CONSTANT',
    'STRING_CONSTANT',
    'PLUS', 'MINUS', 'MULTIPLY', 'DIVIDE',
    'INCR', 'DECR',
    'ASSIGN', 'EQ', 'NEQ', 'LESSTHAN', 'LESSEQ', 'GREATERTHAN', 'GREATEREQ',
    'AND', 'OR', 'NOT',
    'LPAREN', 'RPAREN', 'LBRACE', 'RBRACE', 'SEMICOLON',
    'COMMA', 'DOT'
]

rw_values = reserved_words.values()
tokens += list(rw_values)

# whitespace and single line comments
t_ignore = ' \t\r'
t_ignore_SLCOMMENT = r'//[^\n]*'

# simple operators
t_PLUS = r'\+'
t_MINUS = r'-'
t_MULTIPLY = r'\*'
t_DIVIDE = r'/'
t_INCR = r'\+\+'
t_DECR = r'--'
t_ASSIGN = r'='
t_EQ = r'=='
t_NEQ = r'!='
t_LESSTHAN = r'<'
t_LESSEQ = r'<='
t_GREATERTHAN = r'>'
t_GREATEREQ = r'>='
t_AND = r'&&'
t_OR = r'\|\|'
t_NOT = r'!'
t_LPAREN = r'\('
t_RPAREN = r'\)'
t_LBRACE = r'\{'
t_RBRACE = r'\}'
t_SEMICOLON = r';'
t_COMMA = r','
t_DOT = r'\.'

def t_newline(t):
    r'\n+'
    t.lexer.lineno += len(t.value)

def t_COMMENT(t):
    r'/\*(.|\n)*?\*/'
    t.lexer.lineno += t.value.count('\n')   # no return: comment is discarded

def t_UNTERMINATED_COMMENT(t):
    r'/\*'
    lex_error(f"unterminated comment starting at line {t.lexer.lineno}, column {column(t)}")

def t_FLOAT_CONSTANT(t):               # must come before INT_CONSTANT
    r'[0-9]+\.[0-9]+'
    t.value = float(t.value)
    return t

def t_INT_CONSTANT(t):
    r'[0-9]+'
    t.value = int(t.value)
    return t

def t_STRING_CONSTANT(t):
    r'"[^"\n]*"'
    return t

def t_IDENTIFIER(t):
    r'[A-Za-z][A-Za-z0-9_]*'
    t.type = reserved_words.get(t.value, 'IDENTIFIER')
    return t

def column(t):
    return t.lexpos - t.lexer.lexdata.rfind('\n', 0, t.lexpos)

def lex_error(msg):
    print(f"Lexical error: {msg}")
    sys.exit(1)

def t_error(t):
    lex_error(f"illegal character {t.value[0]!r} at line {t.lexer.lineno}, column {column(t)}")
