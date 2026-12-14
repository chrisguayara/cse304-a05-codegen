"""
CSE 304 Assignment 4
Authors: Christopher Guayara (cguayara  112881441), Kushagra Taneja (kutaneja 116646299)
"""
BUILTIN_TYPES = {'int', 'float', 'boolean', 'string', 'void', 'error', 'null'}
BUILTIN_CLASSES = {'In', 'Out'}      # predefined, so they are not printed

class_table = {}
_counters = {'field': 0, 'constructor': 0, 'method': 0}


def next_id(kind):
    _counters[kind] += 1
    return _counters[kind]


def show_list(items):
    return ', '.join(str(i) for i in items)


def show_opt(item):
    return '' if item is None else str(item)


# records
class TypeRecord:
    """A type: built-in (int, float, boolean, string, void, error, null),
    user(A) (an object of class A) or class-literal(A) (the class A itself).
    Arrays are not part of the A04 subset."""
    BUILTIN, USER, CLASS_LITERAL = 'builtin', 'user', 'class-literal'

    def __init__(self, name, kind=None):
        self.name = name
        if kind is None:
            kind = self.BUILTIN if name in BUILTIN_TYPES else self.USER
        self.kind = kind

    def is_builtin(self, *names):
        return self.kind == self.BUILTIN and (not names or self.name in names)

    def is_user(self):
        return self.kind == self.USER

    def is_class_literal(self):
        return self.kind == self.CLASS_LITERAL

    def is_error(self):
        return self.is_builtin('error')

    def __eq__(self, other):
        return (isinstance(other, TypeRecord)
                and self.kind == other.kind and self.name == other.name)

    def __hash__(self):
        return hash((self.kind, self.name))

    def __repr__(self):
        return str(self)

    def __str__(self):
        if self.kind == self.BUILTIN:
            return self.name
        return f"{self.kind}({self.name})"


# shared type constants
T_INT = TypeRecord('int')
T_FLOAT = TypeRecord('float')
T_BOOLEAN = TypeRecord('boolean')
T_STRING = TypeRecord('string')
T_VOID = TypeRecord('void')
T_ERROR = TypeRecord('error')
T_NULL = TypeRecord('null')


def user_type(class_name):
    return TypeRecord(class_name, TypeRecord.USER)


def class_literal_type(class_name):
    return TypeRecord(class_name, TypeRecord.CLASS_LITERAL)


class VariableRecord:
    def __init__(self, id, name, kind, type):
        self.id = id
        self.name = name
        self.kind = kind             # 'formal' or 'local'
        self.type = type

    def __str__(self):
        return f"VARIABLE {self.id}, {self.name}, {self.kind}, {self.type}"


class FieldRecord:
    def __init__(self, id, name, containing_class, visibility, applicability, type):
        self.id = id
        self.name = name
        self.containing_class = containing_class
        self.visibility = visibility
        self.applicability = applicability
        self.type = type

    def __str__(self):
        return (f"FIELD {self.id}, {self.name}, {self.containing_class}, "
                f"{self.visibility}, {self.applicability}, {self.type}")


class ConstructorRecord:
    def __init__(self, id, visibility, formals, variables, body):
        self.id = id
        self.visibility = visibility
        self.formals = formals       # variable ids
        self.variables = variables   # VariableRecords, in id order
        self.body = body

    def __str__(self):
        lines = [f"CONSTRUCTOR: {self.id}, {self.visibility}",
                 f"Constructor Parameters: {show_list(self.formals)}".rstrip(),
                 "Variable Table:"]
        lines += [str(v) for v in self.variables]
        lines += ["Constructor Body:", str(self.body)]
        return '\n'.join(lines)


class MethodRecord:
    def __init__(self, id, name, containing_class, visibility, applicability,
                 return_type, formals, variables, body):
        self.id = id
        self.name = name
        self.containing_class = containing_class
        self.visibility = visibility
        self.applicability = applicability
        self.return_type = return_type
        self.formals = formals       # variable ids
        self.variables = variables   # VariableRecords, in id order
        self.body = body

    def __str__(self):
        lines = [f"METHOD: {self.id}, {self.name}, {self.containing_class}, "
                 f"{self.visibility}, {self.applicability}, {self.return_type}",
                 f"Method Parameters: {show_list(self.formals)}".rstrip(),
                 "Variable Table:"]
        lines += [str(v) for v in self.variables]
        lines += ["Method Body:", str(self.body)]
        return '\n'.join(lines)


class ClassRecord:
    def __init__(self, name, superclass):
        self.name = name
        self.superclass = superclass # None if there is no super class
        self.constructors = []
        self.methods = []
        self.fields = []

    def __str__(self):
        lines = [f"Class Name: {self.name}",
                 f"Superclass Name: {show_opt(self.superclass)}".rstrip(),
                 "Fields:"]
        lines += [str(f) for f in self.fields]
        lines.append("Constructors:")
        lines += [str(c) for c in self.constructors]
        lines.append("Methods:")
        lines += [str(m) for m in self.methods]
        return '\n'.join(lines)


class Node:
    """Base of all statements and expressions"""
    line_start = None
    line_end = None
    type = None            # expressions: TypeRecord, set by the type checker
    type_correct = None    # statements: True/False, set by the type checker

    def at(self, start, end):
        self.line_start = start
        self.line_end = end
        return self


# statements
class IfStmt(Node):
    def __init__(self, cond, then, els):
        self.cond = cond
        self.then = then
        self.els = els

    def __str__(self):
        return f"If( {self.cond}\n, {self.then}\n, {self.els} )"


class WhileStmt(Node):
    def __init__(self, cond, body):
        self.cond = cond
        self.body = body

    def __str__(self):
        return f"While( {self.cond}\n, {self.body} )"


class ForStmt(Node):
    def __init__(self, init, cond, update, body):
        self.init = init             # init, cond and update may each be None
        self.cond = cond
        self.update = update
        self.body = body

    def __str__(self):
        return (f"For( {show_opt(self.init)}, {show_opt(self.cond)}, "
                f"{show_opt(self.update)}\n, {self.body} )")


class ReturnStmt(Node):
    def __init__(self, value):
        self.value = value           # None for a bare return

    def __str__(self):
        return "Return( )" if self.value is None else f"Return( {self.value} )"


class ExprStmt(Node):
    def __init__(self, expr):
        self.expr = expr

    def __str__(self):
        return f"Expr( {self.expr} )"


class BlockStmt(Node):
    def __init__(self, stmts):
        self.stmts = stmts

    def __str__(self):
        if not self.stmts:
            return "Block([\n])"
        body = '\n, '.join(str(s) for s in self.stmts)
        return f"Block([\n{body}\n])"


class BreakStmt(Node):
    def __str__(self):
        return "Break( )"


class ContinueStmt(Node):
    def __str__(self):
        return "Continue( )"


class SkipStmt(Node):
    def __str__(self):
        return "Skip( )"


# expressions
class ConstExpr(Node):
    def __init__(self, kind, value=None):
        self.kind = kind             # int, float, string, null, true or false
        self.value = value

    def __str__(self):
        if self.kind == 'int':
            return f"Constant(Integer-constant({self.value}))"
        if self.kind == 'float':
            return f"Constant(Float-constant({self.value}))"
        if self.kind == 'string':
            return f'Constant(String-constant("{self.value}"))'
        return f"Constant({self.kind.capitalize()})"


class VarExpr(Node):
    def __init__(self, id):
        self.id = id

    def __str__(self):
        return f"Variable({self.id})"


class UnaryExpr(Node):
    def __init__(self, op, operand):
        self.op = op
        self.operand = operand

    def __str__(self):
        return f"Unary({self.op}, {self.operand})"


class BinaryExpr(Node):
    def __init__(self, op, left, right):
        self.op = op
        self.left = left
        self.right = right

    def __str__(self):
        return f"Binary({self.op}, {self.left}, {self.right})"


class AssignExpr(Node):
    def __init__(self, left, right):
        self.left = left
        self.right = right

    def __str__(self):
        if self.left.type is None or self.right.type is None:
            return f"Assign({self.left}, {self.right})"
        return f"Assign({self.left}, {self.right}, {self.left.type}, {self.right.type})"


class AutoExpr(Node):
    def __init__(self, operand, op, when):
        self.operand = operand
        self.op = op                 # 'inc' or 'dec'
        self.when = when             # 'pre' or 'post'

    def __str__(self):
        return f"Auto({self.operand}, {self.op}, {self.when})"


class FieldAccessExpr(Node):
    def __init__(self, base, name):
        self.base = base
        self.name = name
        self.field_id = None         # set by name resolution

    def __str__(self):
        res = '' if self.field_id is None else f", {self.field_id}"
        return f"Field-access({self.base}, {self.name}{res})"


class MethodCallExpr(Node):
    def __init__(self, base, name, args):
        self.base = base
        self.name = name
        self.args = args
        self.method_id = None        # set by name resolution

    def __str__(self):
        res = '' if self.method_id is None else f", {self.method_id}"
        return f"Method-call({self.base}, {self.name}, [{show_list(self.args)}]{res})"


class NewObjectExpr(Node):
    def __init__(self, class_name, args):
        self.class_name = class_name
        self.args = args
        self.constructor_id = None   # set by name resolution

    def __str__(self):
        res = '' if self.constructor_id is None else f", {self.constructor_id}"
        return f"New-object({self.class_name}, [{show_list(self.args)}]{res})"


class ThisExpr(Node):
    def __str__(self):
        return "This"


class SuperExpr(Node):
    def __str__(self):
        return "Super"


class ClassRefExpr(Node):
    def __init__(self, name):
        self.name = name

    def __str__(self):
        return f"Class-reference({self.name})"


# predefined classes
def builtin_method(id, name, class_name, return_type, formal=None):
    variables, formals = [], []
    if formal is not None:
        variables.append(VariableRecord(1, formal[0], 'formal', TypeRecord(formal[1])))
        formals.append(1)
    return MethodRecord(id, name, class_name, 'public', 'static', TypeRecord(return_type),
                        formals, variables, BlockStmt([]))


def add_builtin_classes():
    """Builtins get negative ids so user ids stay unique and still start at 1."""
    in_class = ClassRecord('In', None)
    in_class.methods = [builtin_method(-1, 'scan_int', 'In', 'int'),
                        builtin_method(-2, 'scan_float', 'In', 'float')]
    out_class = ClassRecord('Out', None)
    out_class.methods = [builtin_method(-3, 'print', 'Out', 'void', ('i', 'int')),
                         builtin_method(-4, 'print', 'Out', 'void', ('f', 'float')),
                         builtin_method(-5, 'print', 'Out', 'void', ('b', 'boolean')),
                         builtin_method(-6, 'print', 'Out', 'void', ('s', 'string'))]
    class_table['In'] = in_class
    class_table['Out'] = out_class


def reset_tables():
    class_table.clear()
    for kind in _counters:
        _counters[kind] = 0
    add_builtin_classes()


def print_ast():
    separator = '-' * 74
    print(separator)
    for cr in class_table.values():
        if cr.name not in BUILTIN_CLASSES:
            print(cr)
            print(separator)
