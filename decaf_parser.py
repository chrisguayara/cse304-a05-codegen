"""
CSE 304 Assignment 5
Authors: Christopher Guayara (cguayara  112881441), Kushagra Taneja (kutaneja 116646299)
"""
import sys
import ply.yacc as yacc
from decaf_lexer import tokens
import decaf_ast as ast

lexer = None
source_text = ""       


# errors
def column(pos):
    return pos - source_text.rfind('\n', 0, pos)


def sem_error(msg, line, pos):
    print(f"Error at line {line}, column {column(pos)}: {msg}")
    sys.exit(1)


def p_error(p):
    if p is None:
        print(f"Syntax error at line {lexer.lineno}, column {column(len(source_text))}: "
              f"unexpected end of input")
    else:
        print(f"Syntax error at line {p.lineno}, column {column(p.lexpos)}: "
              f"unexpected token {p.type} ({p.value!r})")
    sys.exit(1)


# context
class Context:
    """State for the constructor/method currently being parsed."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.scopes = [{}]        # scopes[0] holds formals + top-level locals
        self.block_stack = []     # True if that block pushed a scope
        self.in_body = False
        self.vars = []            # VariableRecords, in id order
        self.formals = []         # ids of formal params
        self.current_class = None if not hasattr(self, 'current_class') else self.current_class


ctx = Context()


def declare_var(name, kind, type_, line, pos):
    scope = ctx.scopes[-1]
    if name in scope:
        sem_error(f"variable '{name}' is already declared in this scope", line, pos)
    vid = len(ctx.vars) + 1
    ctx.vars.append(ast.VariableRecord(vid, name, kind, type_))
    scope[name] = vid
    return vid


def span(p):
    return p.linespan(1)[0], p.linespan(len(p) - 1)[1]


def S(s):
    """A declaration statement yields None; elsewhere it acts as a skip."""
    return s if s is not None else ast.SkipStmt()


# classes
def p_program(p):
    '''program : class_decl_list'''


def p_class_decl_list(p):
    '''class_decl_list : class_decl_list class_decl
                       | empty'''


def p_class_decl(p):
    '''class_decl : class_head LBRACE class_body_decl_list RBRACE'''


def p_class_head(p):
    '''class_head : CLASS IDENTIFIER extends_opt'''
    name = p[2]
    if name in ast.class_table:
        sem_error(f"class '{name}' is already defined", p.lineno(2), p.lexpos(2))
    cr = ast.ClassRecord(name, p[3])
    ast.class_table[name] = cr
    ctx.current_class = cr


def p_extends_opt(p):
    '''extends_opt : EXTENDS IDENTIFIER
                   | empty'''
    p[0] = p[2] if len(p) == 3 else None


def p_class_body_decl_list(p):
    '''class_body_decl_list : class_body_decl_list class_body_decl
                            | empty'''


def p_class_body_decl(p):
    '''class_body_decl : field_decl
                       | method_decl
                       | constructor_decl'''



def p_field_decl(p):
    '''field_decl : modifier var_decl'''
    vis, app = p[1]
    type_, names = p[2]
    cls = ctx.current_class
    for (name, line, pos) in names:
        if any(f.name == name for f in cls.fields):
            sem_error(f"field '{name}' is already declared in class '{cls.name}'", line, pos)
        cls.fields.append(ast.FieldRecord(ast.next_id('field'), name, cls.name, vis, app, type_))


def p_modifier(p):
    '''modifier : PUBLIC STATIC
                | PUBLIC
                | PRIVATE STATIC
                | PRIVATE
                | STATIC
                | empty'''
    vis, app = 'private', 'instance'
    for tok in p[1:]:
        if tok == 'public':
            vis = 'public'
        elif tok == 'private':
            vis = 'private'
        elif tok == 'static':
            app = 'static'
    p[0] = (vis, app)


def p_var_decl(p):
    '''var_decl : type variables SEMICOLON'''
    p[0] = (p[1], p[2])


def p_type(p):
    '''type : INT
            | FLOAT
            | BOOLEAN
            | STRING
            | VOID
            | IDENTIFIER'''
    p[0] = ast.TypeRecord(p[1])


def p_variables(p):
    '''variables : variables COMMA variable
                 | variable'''
    p[0] = [p[1]] if len(p) == 2 else p[1] + [p[3]]


def p_variable(p):
    '''variable : IDENTIFIER'''
    p[0] = (p[1], p.lineno(1), p.lexpos(1))


# methods / constructors
def p_method_decl(p):
    '''method_decl : modifier type IDENTIFIER LPAREN formals_opt RPAREN block'''
    vis, app = p[1]
    cls = ctx.current_class
    cls.methods.append(ast.MethodRecord(ast.next_id('method'), p[3], cls.name, vis, app,
                                        p[2], p[5], ctx.vars, p[7]))
    ctx.reset()


def p_constructor_decl(p):
    '''constructor_decl : modifier IDENTIFIER LPAREN formals_opt RPAREN block'''
    cls = ctx.current_class
    if p[2] != cls.name:
        sem_error(f"constructor name '{p[2]}' does not match class name '{cls.name}'",
                  p.lineno(2), p.lexpos(2))
    cls.constructors.append(ast.ConstructorRecord(ast.next_id('constructor'), p[1][0],
                                                  p[4], ctx.vars, p[6]))
    ctx.reset()


def p_formals_opt(p):
    '''formals_opt : formals
                   | empty'''
    p[0] = p[1] if p[1] is not None else []


def p_formals(p):
    '''formals : formals COMMA formal_param
               | formal_param'''
    p[0] = [p[1]] if len(p) == 2 else p[1] + [p[3]]


def p_formal_param(p):
    '''formal_param : type variable'''
    name, line, pos = p[2]
    p[0] = declare_var(name, 'formal', p[1], line, pos)


precedence = (
    ('right', 'ASSIGN'),
    ('left', 'OR'),
    ('left', 'AND'),
    ('left', 'EQ', 'NEQ'),
    ('nonassoc', 'LESSTHAN', 'LESSEQ', 'GREATERTHAN', 'GREATEREQ'),
    ('left', 'PLUS', 'MINUS'),
    ('left', 'MULTIPLY', 'DIVIDE'),
    ('right', 'UMINUS'),
    ('nonassoc', 'IFX'),
    ('nonassoc', 'ELSE'),
)


# statements
def p_block(p):
    '''block : LBRACE push_scope stmt_list RBRACE'''
    if ctx.block_stack.pop():
        ctx.scopes.pop()
    p[0] = ast.BlockStmt(p[3]).at(*span(p))


def p_push_scope(p):
    '''push_scope :'''
    
    if not ctx.in_body:
        ctx.in_body = True
        ctx.block_stack.append(False)
    else:
        ctx.scopes.append({})
        ctx.block_stack.append(True)


def p_stmt_list(p):
    '''stmt_list : stmt_list stmt
                 | empty'''
    if len(p) == 3:
        p[0] = p[1] + ([p[2]] if p[2] is not None else [])
    else:
        p[0] = []


def p_stmt_if(p):
    '''stmt : IF LPAREN expr RPAREN stmt %prec IFX
            | IF LPAREN expr RPAREN stmt ELSE stmt'''
    then = S(p[5])
    els = S(p[7]) if len(p) == 8 else ast.SkipStmt()
    p[0] = ast.IfStmt(p[3], then, els).at(*span(p))


def p_stmt_while(p):
    '''stmt : WHILE LPAREN expr RPAREN stmt'''
    p[0] = ast.WhileStmt(p[3], S(p[5])).at(*span(p))


def p_stmt_for(p):
    '''stmt : FOR LPAREN stmt_expr_opt SEMICOLON expr_opt SEMICOLON stmt_expr_opt RPAREN stmt'''
    p[0] = ast.ForStmt(p[3], p[5], p[7], S(p[9])).at(*span(p))


def p_stmt_return(p):
    '''stmt : RETURN expr_opt SEMICOLON'''
    p[0] = ast.ReturnStmt(p[2]).at(*span(p))


def p_stmt_expr_stmt(p):
    '''stmt : stmt_expr SEMICOLON'''
    p[0] = ast.ExprStmt(p[1]).at(*span(p))


def p_stmt_break(p):
    '''stmt : BREAK SEMICOLON'''
    p[0] = ast.BreakStmt().at(*span(p))


def p_stmt_continue(p):
    '''stmt : CONTINUE SEMICOLON'''
    p[0] = ast.ContinueStmt().at(*span(p))


def p_stmt_block(p):
    '''stmt : block'''
    p[0] = p[1]


def p_stmt_var_decl(p):
    '''stmt : var_decl'''
    type_, names = p[1]
    for (name, line, pos) in names:
        declare_var(name, 'local', type_, line, pos)
    p[0] = None          

def p_stmt_skip(p):
    '''stmt : SEMICOLON'''
    p[0] = ast.SkipStmt().at(*span(p))


def p_stmt_expr_opt(p):
    '''stmt_expr_opt : stmt_expr
                     | empty'''
    p[0] = p[1]


def p_expr_opt(p):
    '''expr_opt : expr
                | empty'''
    p[0] = p[1]


def p_stmt_expr(p):
    '''stmt_expr : assign
                 | auto
                 | method_invocation'''
    p[0] = p[1]


# expressions
def p_literal(p):
    '''literal : INT_CONSTANT
               | FLOAT_CONSTANT
               | STRING_CONSTANT
               | NULL
               | TRUE
               | FALSE'''
    tok = p.slice[1].type
    if tok == 'INT_CONSTANT':
        node = ast.ConstExpr('int', p[1])
    elif tok == 'FLOAT_CONSTANT':
        node = ast.ConstExpr('float', p[1])
    elif tok == 'STRING_CONSTANT':
        node = ast.ConstExpr('string', p[1][1:-1])      # strip quotes from string literal
    else:
        node = ast.ConstExpr(tok.lower())
    p[0] = node.at(*span(p))


def p_primary_literal(p):
    '''primary : literal'''
    p[0] = p[1]


def p_primary_this(p):
    '''primary : THIS'''
    p[0] = ast.ThisExpr().at(*span(p))


def p_primary_super(p):
    '''primary : SUPER'''
    p[0] = ast.SuperExpr().at(*span(p))


def p_primary_paren(p):
    '''primary : LPAREN expr RPAREN'''
    p[0] = p[2]


def p_primary_new(p):
    '''primary : NEW IDENTIFIER LPAREN args_opt RPAREN'''
    p[0] = ast.NewObjectExpr(p[2], p[4]).at(*span(p))


def p_primary_lhs(p):
    '''primary : lhs
               | method_invocation'''
    p[0] = p[1]


def p_lhs(p):
    '''lhs : field_access'''
    p[0] = p[1]


def p_field_access_dot(p):
    '''field_access : primary DOT IDENTIFIER'''
    p[0] = ast.FieldAccessExpr(p[1], p[3]).at(*span(p))


def p_field_access_id(p):
    '''field_access : IDENTIFIER'''
    name = p[1]
    for scope in reversed(ctx.scopes):          
        if name in scope:
            p[0] = ast.VarExpr(scope[name]).at(*span(p))
            return
    if name in ast.class_table:
        p[0] = ast.ClassRefExpr(name).at(*span(p))
        return
    sem_error(f"undeclared variable or class '{name}'", p.lineno(1), p.lexpos(1))


def p_method_invocation(p):
    '''method_invocation : field_access LPAREN args_opt RPAREN'''
    fa = p[1]
    if not isinstance(fa, ast.FieldAccessExpr):
        sem_error("method calls must name an explicit object or class (e.g. this.f(x))",
                  p.lineno(2), p.lexpos(2))
    p[0] = ast.MethodCallExpr(fa.base, fa.name, p[3]).at(*span(p))


def p_args_opt(p):
    '''args_opt : args
                | empty'''
    p[0] = p[1] if p[1] is not None else []


def p_args(p):
    '''args : args COMMA expr
            | expr'''
    p[0] = [p[1]] if len(p) == 2 else p[1] + [p[3]]


def check_lvalue(lhs, p, n):
    if isinstance(lhs, ast.ClassRefExpr):
        sem_error("cannot assign to / modify a class name", p.lineno(n), p.lexpos(n))


def p_assign(p):
    '''assign : lhs ASSIGN expr'''
    check_lvalue(p[1], p, 2)
    p[0] = ast.AssignExpr(p[1], p[3]).at(*span(p))


def p_auto(p):
    '''auto : lhs INCR
            | lhs DECR
            | INCR lhs
            | DECR lhs'''
    if p.slice[1].type in ('INCR', 'DECR'):
        op, operand, when = p.slice[1].type, p[2], 'pre'
    else:
        op, operand, when = p.slice[2].type, p[1], 'post'
    check_lvalue(operand, p, 1)
    p[0] = ast.AutoExpr(operand, 'inc' if op == 'INCR' else 'dec', when).at(*span(p))


BINOPS = {'+': 'add', '-': 'sub', '*': 'mul', '/': 'div', '&&': 'and', '||': 'or',
          '==': 'eq', '!=': 'neq', '<': 'lt', '<=': 'leq', '>': 'gt', '>=': 'geq'}


def p_expr(p):
    '''expr : primary
            | assign
            | auto
            | expr PLUS expr
            | expr MINUS expr
            | expr MULTIPLY expr
            | expr DIVIDE expr
            | expr AND expr
            | expr OR expr
            | expr EQ expr
            | expr NEQ expr
            | expr LESSTHAN expr
            | expr LESSEQ expr
            | expr GREATERTHAN expr
            | expr GREATEREQ expr
            | PLUS expr %prec UMINUS
            | MINUS expr %prec UMINUS
            | NOT expr %prec UMINUS'''
    if len(p) == 2:
        p[0] = p[1]
    elif len(p) == 4:
        p[0] = ast.BinaryExpr(BINOPS[p[2]], p[1], p[3]).at(*span(p))
    elif p[1] == '+':                      
        p[0] = p[2]
    else:
        p[0] = ast.UnaryExpr('uminus' if p[1] == '-' else 'neg', p[2]).at(*span(p))


def p_empty(p):
    '''empty :'''
    pass