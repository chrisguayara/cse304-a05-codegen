"""
CSE 304 Assignment 4
Authors: Christopher Guayara (cguayara  112881441), Kushagra Taneja (kutaneja 116646299)

Type checking and name resolution for Decaf.

Layout
  1. Error reporting                         (shared, done)
  2. Subtype relation + class helpers        (shared, done)
  3. Context for the current method/ctor     (shared, done)
  4. Driver: check_program / check_stmt / check_expr dispatch   (shared, done)
  5. Statements                              -> PARTNER A
  6. Expressions without names to resolve    -> PARTNER A (leaves done)
  7. Name resolution: field / method / new   -> PARTNER B

Conventions
  * check_expr(e) MUST set e.type and return it (use the `typed` helper).
  * check_stmt(s) MUST set s.type_correct and return it.
  * Only report an error where it is first detected. If an operand already has
    type error, its error was reported below us: just propagate T_ERROR
    without a new message, so one mistake doesn't cascade into ten.
"""
import decaf_ast as ast
from decaf_ast import (T_INT, T_FLOAT, T_BOOLEAN, T_STRING, T_VOID, T_ERROR, T_NULL,
                       user_type, class_literal_type)
ARITH_OPS = {'add', 'sub', 'mul', 'div'}
BOOL_OPS = {'and', 'or'}
COMPARE_OPS = {'lt', 'leq', 'gt', 'geq'}
EQUALITY_OPS = {'eq', 'neq'}

# ---------------------------------------------------------------------------
# 1. Error reporting
# ---------------------------------------------------------------------------
errors = []     # list of (line, message)


def report(node, msg):
    line = node.line_start if node is not None and node.line_start is not None else '?'
    errors.append((line, msg))





def format_errors():
    ordered = sorted(errors, key=lambda e: (e[0] if isinstance(e[0], int) else 0))
    return [f"Type error at line {line}: {msg}" for line, msg in ordered]


# ---------------------------------------------------------------------------
# 2. Subtype relation and class helpers
# ---------------------------------------------------------------------------
def is_subclass(a, b):
    """True if class a is b or (transitively) extends b."""
    seen = set()
    while a is not None and a not in seen:
        if a == b:
            return True
        seen.add(a)
        cr = ast.class_table.get(a)
        a = cr.superclass if cr is not None else None
    return False


def is_subtype(s, t):
    """s <: t, per section 2 of the handout."""
    if s == t:
        return True
    if s == T_INT and t == T_FLOAT:
        return True
    if s.is_user() and t.is_user():
        return is_subclass(s.name, t.name)
    if s == T_NULL and t.is_user():
        return True
    if s.is_class_literal() and t.is_class_literal():
        return is_subclass(s.name, t.name)
    return False


def is_numeric(t):
    return t == T_INT or t == T_FLOAT


def superclass_chain(class_name):
    """Yields ClassRecords from class_name upward: A, then A's super, ..."""
    seen = set()
    while class_name is not None and class_name not in seen:
        seen.add(class_name)
        cr = ast.class_table.get(class_name)
        if cr is None:
            return
        yield cr
        class_name = cr.superclass


def formal_types(member):
    """Declared parameter types (in order) of a MethodRecord/ConstructorRecord."""
    by_id = {v.id: v for v in member.variables}
    return [by_id[i].type for i in member.formals]


# ---------------------------------------------------------------------------
# 3. Context: where we are while checking
# ---------------------------------------------------------------------------
class Context:
    def __init__(self):
        self.cls = None           # ClassRecord being checked
        self.member = None        # MethodRecord or ConstructorRecord
        self.vars = {}            # variable id -> VariableRecord
        self.return_type = None   # declared return type (T_VOID for constructors)

    def enter(self, cls, member, return_type):
        self.cls = cls
        self.member = member
        self.vars = {v.id: v for v in member.variables}
        self.return_type = return_type


ctx = Context()


# ---------------------------------------------------------------------------
# 4. Driver
# ---------------------------------------------------------------------------
def check_program():
    """Type-check every user class. Returns the list of formatted errors
    (empty means success; the AST is then decorated and ready to print)."""
    errors.clear()
    for cr in ast.class_table.values():
        if cr.name in ast.BUILTIN_CLASSES:
            continue
        for c in cr.constructors:
            ctx.enter(cr, c, T_VOID)
            check_stmt(c.body)
        for m in cr.methods:
            ctx.enter(cr, m, m.return_type)
            check_stmt(m.body)
    return format_errors()


def typed(e, t):
    e.type = t
    return t


def correct(s, ok):
    s.type_correct = bool(ok)
    return s.type_correct


def check_stmt(s):
    handler = STMT_CHECKERS.get(type(s))
    if handler is None:
        raise TypeError(f"no type rule for statement {type(s).__name__}")
    return correct(s, handler(s))


def check_expr(e):
    handler = EXPR_CHECKERS.get(type(e))
    if handler is None:
        raise TypeError(f"no type rule for expression {type(e).__name__}")
    return typed(e, handler(e))


def check_opt_expr(e):
    """For optional parts (for-loop init/update). None counts as correct."""
    return True if e is None else not check_expr(e).is_error()


# ---------------------------------------------------------------------------
# 5. Statements                                                  PARTNER A
#    Each returns True if the statement is type correct.
# ---------------------------------------------------------------------------
def check_condition(cond, what):
    """A loop/if condition must be boolean. Returns True if it is."""
    t = check_expr(cond)
    if t.is_error():
        return False            # already reported further down
    if t != T_BOOLEAN:
        report(cond, f"the condition of {what} must be boolean, but has type {t}")
        return False
    return True


def check_if(s):
    # Check every part (no short-circuit) so all errors get reported.
    cond_ok = check_condition(s.cond, "an if statement")
    then_ok = check_stmt(s.then)
    else_ok = check_stmt(s.els)
    return cond_ok and then_ok and else_ok


def check_while(s):
    cond_ok = check_condition(s.cond, "a while loop")
    body_ok = check_stmt(s.body)
    return cond_ok and body_ok


def check_for(s):
    init_ok = check_opt_expr(s.init)
    cond_ok = True if s.cond is None else check_condition(s.cond, "a for loop")
    update_ok = check_opt_expr(s.update)
    body_ok = check_stmt(s.body)
    return init_ok and cond_ok and update_ok and body_ok


def check_return(s):
    expected = ctx.return_type          # T_VOID inside constructors
    if s.value is None:
        if expected == T_VOID:
            return True
        report(s, f"missing return value: the method returns {expected}")
        return False
    t = check_expr(s.value)
    if t.is_error():
        return False            # already reported further down
    if expected == T_VOID:
        report(s, f"cannot return a value (of type {t}) from a void method or a constructor")
        return False
    if not is_subtype(t, expected):
        report(s, f"cannot return a value of type {t} from a method that returns {expected}")
        return False
    return True


def check_expr_stmt(s):
    return not check_expr(s.expr).is_error()


def check_block(s):
    # Check every statement (don't short-circuit) so all errors are reported.
    results = [check_stmt(x) for x in s.stmts]
    return all(results)


def check_trivial_stmt(s):
    return True


STMT_CHECKERS = {
    ast.IfStmt: check_if,
    ast.WhileStmt: check_while,
    ast.ForStmt: check_for,
    ast.ReturnStmt: check_return,
    ast.ExprStmt: check_expr_stmt,
    ast.BlockStmt: check_block,
    ast.BreakStmt: check_trivial_stmt,
    ast.ContinueStmt: check_trivial_stmt,
    ast.SkipStmt: check_trivial_stmt,
}


# ---------------------------------------------------------------------------
# 6. Expressions with no names to resolve                       PARTNER A
#    Each returns the expression's TypeRecord (check_expr stores it).
# ---------------------------------------------------------------------------
CONST_TYPES = {'int': T_INT, 'float': T_FLOAT, 'string': T_STRING,
               'true': T_BOOLEAN, 'false': T_BOOLEAN, 'null': T_NULL}


def check_const(e):
    return CONST_TYPES[e.kind]


def check_var(e):
    return ctx.vars[e.id].type


def check_this(e):
    return user_type(ctx.cls.name)


def check_super(e):
    if ctx.cls.superclass is None:
        report(e, f"'super' used in class '{ctx.cls.name}', which has no superclass")
        return T_ERROR
    return user_type(ctx.cls.superclass)


def check_class_ref(e):
    # The parser only builds Class-reference for names already in the class table.
    if e.name not in ast.class_table:
        report(e, f"unknown class '{e.name}'")
        return T_ERROR
    return class_literal_type(e.name)


def check_unary(e):
    t = check_expr(e.operand)
    if t.is_error():
        return T_ERROR          # already reported further down
    if e.op == 'uminus':
        if is_numeric(t):
            return t
        report(e, f"unary minus needs an int or float operand, but got {t}")
    elif e.op == 'neg':
        if t == T_BOOLEAN:
            return T_BOOLEAN
        report(e, f"'!' needs a boolean operand, but got {t}")
    else:
        raise TypeError(f"unknown unary operator {e.op}")
    return T_ERROR


def check_binary(e):
    left = check_expr(e.left)
    right = check_expr(e.right)
    if left.is_error() or right.is_error():
        return T_ERROR          # already reported further down

    if e.op in ARITH_OPS:
        if left == T_INT and right == T_INT:
            return T_INT
        if is_numeric(left) and is_numeric(right):
            return T_FLOAT
        wanted = "int or float operands"
    elif e.op in BOOL_OPS:
        if left == T_BOOLEAN and right == T_BOOLEAN:
            return T_BOOLEAN
        wanted = "boolean operands"
    elif e.op in COMPARE_OPS:
        if is_numeric(left) and is_numeric(right):
            return T_BOOLEAN
        wanted = "int or float operands"
    elif e.op in EQUALITY_OPS:
        if is_subtype(left, right) or is_subtype(right, left):
            return T_BOOLEAN
        wanted = "operands where one type is a subtype of the other"
    else:
        raise TypeError(f"unknown binary operator {e.op}")

    report(e, f"'{e.op}' needs {wanted}, but got {left} and {right}")
    return T_ERROR


def check_assign(e):
    # Check both sides unconditionally: both types are printed in the AST.
    left = check_expr(e.left)
    right = check_expr(e.right)
    if left.is_error() or right.is_error():
        return T_ERROR          # already reported further down
    if not is_subtype(right, left):
        report(e, f"cannot assign a value of type {right} to a target of type {left}")
        return T_ERROR
    return right


def check_auto(e):
    t = check_expr(e.operand)
    if t.is_error():
        return T_ERROR          # already reported further down
    if is_numeric(t):
        return t
    symbol = '++' if e.op == 'inc' else '--'
    report(e, f"'{symbol}' needs an int or float operand, but got {t}")
    return T_ERROR

# ---------------------------------------------------------------------------
# 7. Name resolution                                            
# ---------------------------------------------------------------------------
def is_accessible(member_class, visibility):
    """public: always. private: only from code inside the declaring class"""
    return visibility   == 'public' or ctx.cls.name ==   member_class 


def is_applicable(member, arg_types):
    """True if len matches and each arg type <: the formal's declared type."""
    params = formal_types(member)
    return (len(params) == len(arg_types)
            and all(is_subtype(a, p) for a, p in zip(arg_types, params)))
            
def more_specific(m1, m2):
    """True if m1 is more specific than m2 per specifications"""
    return all(is_subtype(a, b) for a, b in zip(formal_types(m1), formal_types(m2)))


def most_specific(cands):
    """Needed for the overloaded built-in Out.print; user code has no overloads."""
    for m in cands:
        if all(more_specific(m, o) for o in cands):
            return m
    return cands[0]

def resolve_field(class_name, name, static):
    """Walk up from class_name; first class declaring an accessible field `name`
    with matching static-ness wins."""
    for cr in superclass_chain(class_name):
        for f in cr.fields:
            if (f.name == name and (f.applicability == 'static') == static
                    and is_accessible(cr.name, f.visibility)):
                return f
    return None


def resolve_method(class_name, name, static, arg_types):
    for cr in superclass_chain(class_name):
        cands = [m for m in cr.methods
                 if m.name == name and (m.applicability == 'static') == static
                 and is_accessible(cr.name, m.visibility)
                 and is_applicable(m, arg_types)]
        if cands:
            return most_specific(cands)
    return None


def resolve_constructor(class_name, arg_types):
    """Returns (found, record). A class with no declared constructor gets an
    implicit no-arg one: found=True, record=None (so no id is printed)."""
    cr = ast.class_table[class_name]
    if not cr.constructors:
        return (len(arg_types) == 0), None
    for c in cr.constructors:
        if is_applicable(c, arg_types) and is_accessible(cr.name, c.visibility):
            return True, c
    return False, None


def check_field_access(e):
    base_t = check_expr(e.base)
    if base_t.is_error():
        return T_ERROR          # already reported further down
    info = base_class(e, base_t, "field")
    if info is None:
        return T_ERROR
    cname, static = info
    f = resolve_field(cname, e.name, static)
    if f is None:
        explain_member_failure(e, cname, e.name, static, "field")
        return T_ERROR
    e.field_id = f.id
    return f.type


def check_method_call(e):
    base_t = check_expr(e.base)
    arg_types = [check_expr(a) for a in e.args]     # always check every arg
    if base_t.is_error() or any(t.is_error() for t in arg_types):
        return T_ERROR          # already reported further down
    info = base_class(e, base_t, "method")
    if info is None:
        return T_ERROR
    cname, static = info
    m = resolve_method(cname, e.name, static, arg_types)
    if m is None:
        explain_member_failure(e, cname, e.name, static, "method", arg_types)
        return T_ERROR
    e.method_id = m.id
    return m.return_type


def check_new_object(e):
    arg_types = [check_expr(a) for a in e.args]
    if any(t.is_error() for t in arg_types):
        return T_ERROR
    if e.class_name not in ast.class_table:
        report(e, f"class '{e.class_name}' is not defined")
        return T_ERROR
    ok, c = resolve_constructor(e.class_name, arg_types)
    if not ok:
        cr = ast.class_table[e.class_name]
        if cr.constructors and not is_accessible(cr.name, cr.constructors[0].visibility) \
                and is_applicable(cr.constructors[0], arg_types):
            report(e, f"constructor of class '{e.class_name}' is private")
        elif cr.constructors:
            params = ', '.join(str(t) for t in formal_types(cr.constructors[0]))
            given = ', '.join(str(t) for t in arg_types)
            report(e, f"constructor of '{e.class_name}' expects ({params}) "
                      f"but was called with ({given})")
        else:
            report(e, f"class '{e.class_name}' has no constructor taking arguments")
        return T_ERROR
    if c is not None:
        e.constructor_id = c.id
    return user_type(e.class_name)


EXPR_CHECKERS = {
    ast.ConstExpr: check_const,
    ast.VarExpr: check_var,
    ast.ThisExpr: check_this,
    ast.SuperExpr: check_super,
    ast.ClassRefExpr: check_class_ref,
    ast.UnaryExpr: check_unary,
    ast.BinaryExpr: check_binary,
    ast.AssignExpr: check_assign,
    ast.AutoExpr: check_auto,
    ast.FieldAccessExpr: check_field_access,
    ast.MethodCallExpr: check_method_call,
    ast.NewObjectExpr: check_new_object,
}


def base_class(e, base_t, what):
    """Returns (class_name, is_static_access) or None after reporting."""
    if base_t.is_user() or base_t.is_class_literal():
        if base_t.name not in ast.class_table:
            report(e, f"class '{base_t.name}' is not defined")
            return None
        return base_t.name, base_t.is_class_literal()
    report(e, f"cannot access {what} '{e.name}' on a value of type {base_t}")
    return None


def explain_member_failure(e, class_name, name, static, what, arg_types=None):
    """Called when resolution failed: find the first same-named member and say why."""
    attr = 'fields' if what == 'field' else 'methods'
    for cr in superclass_chain(class_name):
        for m in getattr(cr, attr):
            if m.name != name:
                continue
            if (m.applicability == 'static') != static:
                if static:
                    report(e, f"{what} '{name}' is an instance {what}; "
                              f"access it through an object, not the class")
                else:
                    report(e, f"{what} '{name}' is static; "
                              f"access it through the class name")
            elif not is_accessible(cr.name, m.visibility):
                report(e, f"{what} '{name}' is private in class '{cr.name}'")
            else:
                params = ', '.join(str(t) for t in formal_types(m))
                given = ', '.join(str(t) for t in arg_types)
                report(e, f"method '{name}' expects ({params}) but was called with ({given})")
            return
    report(e, f"class '{class_name}' has no {what} named '{name}'")
