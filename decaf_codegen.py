"""
CSE 304 Assignment 5
Authors: Christopher Guayara (cguayara  112881441), Kushagra Taneja (kutaneja 116646299)

Intermediate code generation for Decaf. Works on the AST after type checking
and name resolution (every expression has .type; field accesses, method calls
and new-object expressions carry the resolved id).

Layout
  1. Storage layout: static-area offsets, object offsets, object sizes
  2. FunctionGen: code for one method or constructor
       registers, labels, statements, expressions, calls
  3. generate_program(): walks the class table and builds the Program

Conventions
  * Static method: formals in a0, a1, ...  Instance method / constructor:
    'this' in a0, formals in a1, a2, ...
  * Every local variable gets its own temporary register (t0, t1, ...) when the
    function starts; intermediate values get fresh temporaries after that.
  * gen_expr(e) returns the name of the register holding e's value.
  * Booleans are 1 / 0. null is -1 (NULL_REF): heap addresses are never
    negative, while 0 can be the address of a real object.
  * int values are converted with itof wherever a float is expected (mixed
    arithmetic, assignment, arguments, return values).
  * Calls: the caller saves the argument registers of the current function
    and the temporaries that are live across the call, moves the actuals into
    a0.., calls, copies a0 into a fresh temporary (the return value), then
    restores in reverse order.
"""
import sys
from decimal import Decimal

import decaf_ast as ast
import decaf_absmc as am
from decaf_ast import T_INT, T_FLOAT, T_BOOLEAN, T_VOID
from decaf_typecheck import formal_types


NULL_REF = -1


class CodegenError(Exception):
    pass



class Layout:
    def __init__(self):
        self.static_offset = {}     # field id -> offset from sap
        self.instance_offset = {}   # field id -> offset from object base
        self.size = {}              # class name -> number of cells in an object
        self.static_count = 0

        for cr in ast.class_table.values():
            for f in cr.fields:
                if f.applicability == 'static':
                    self.static_offset[f.id] = self.static_count
                    self.static_count += 1
        for name in ast.class_table:
            self.object_size(name)

    def object_size(self, name, visiting=None):
        """Fields of the superclasses come first, then this class's own
        non-static fields (public or private), in declaration order."""
        if name in self.size:
            return self.size[name]
        cr = ast.class_table.get(name)
        if cr is None:
            return 0
        visiting = visiting or set()
        if name in visiting:            # cyclic 'extends': stop
            return 0
        visiting.add(name)
        offset = self.object_size(cr.superclass, visiting) if cr.superclass else 0
        for f in cr.fields:
            if f.applicability != 'static':
                self.instance_offset[f.id] = offset
                offset += 1
        self.size[name] = offset
        return offset


def method_label(m):
    if m.id < 0:                      
        return f"M_{m.name}_b{-m.id}"
    return f"M_{m.name}_{m.id}"


def constructor_label(c):
    return f"C_{c.id}"


class Labels:
    """Program-wide counters so every generated label is unique."""
    def __init__(self):
        self.counts = {}

    def new(self, kind):
        self.counts[kind] = self.counts.get(kind, 0) + 1
        return self.counts[kind]



class FunctionGen:
    def __init__(self, gen, cls, member, label, is_static, return_type, title):
        self.gen = gen
        self.cls = cls
        self.member = member
        self.return_type = return_type
        self.fn = am.Function(label, title)
        self.vars = {v.id: v for v in member.variables}
        self.temp_count = 0
        self.loops = []                 # (continue label, break label)
        self.dead = set()               # temporaries whose value is no longer needed
        self.stmt_base = 0              # first temporary of the current statement

        # registers for formals and locals
        self.reg_of = {}
        first = 0 if is_static else 1
        for i, vid in enumerate(member.formals):
            self.reg_of[vid] = f"a{i + first}"
        self.num_arg_regs = len(member.formals) + first
        self.locals = []
        for v in member.variables:
            if v.id not in self.reg_of:
                self.reg_of[v.id] = self.new_temp()
                self.locals.append(v)
        self.num_locals = self.temp_count

    def new_temp(self):
        r = f"t{self.temp_count}"
        self.temp_count += 1
        return r

    def emit(self, op, *args, comment=None):
        self.fn.emit(op, *args, comment=comment)

    def label(self, name):
        self.fn.label_here(name)

    def const_int(self, value):
        r = self.new_temp()
        self.emit('move_immed_i', r, value)
        return r

    def const_float(self, value):
        r = self.new_temp()
        self.emit('move_immed_f', r, float_literal(value))
        return r

    def convert(self, reg, from_t, to_t):
        """int -> float where a float is expected; otherwise unchanged."""
        if from_t == T_INT and to_t == T_FLOAT:
            r = self.new_temp()
            self.emit('itof', r, reg)
            return r
        return reg

    def run(self):
        # Give every local a value up front, so no register is ever read
        # (or saved around a call) before it has been written.
        for v in self.locals:
            r = self.reg_of[v.id]
            if v.type == T_FLOAT:
                self.emit('move_immed_f', r, '0.0', comment=f"initialize local {v.name}")
            else:
                self.emit('move_immed_i', r, 0, comment=f"initialize local {v.name}")
        self.gen_stmt(self.member.body)
        if not self.fn.last_is_ret():
            self.emit('ret')            # void methods / constructors fall off the end
        return self.fn

    #
    def gen_stmt(self, s):
        handler = getattr(self, 'stmt_' + type(s).__name__, None)
        if handler is None:
            raise CodegenError(f"no code generation rule for {type(s).__name__}")
        self.stmt_base = self.temp_count    # temporaries of earlier statements are dead
        handler(s)

    def stmt_BlockStmt(self, s):
        for x in s.stmts:
            self.gen_stmt(x)

    def stmt_SkipStmt(self, s):
        pass

    def stmt_ExprStmt(self, s):
        self.gen_expr(s.expr)           # value (if any) is discarded

    def stmt_IfStmt(self, s):
        n = self.gen.labels.new('if')
        else_l, end_l = f"if_{n}_else", f"if_{n}_end"
        c = self.gen_expr(s.cond)
        self.emit('bz', c, else_l, comment="if condition false -> else")
        self.gen_stmt(s.then)
        if not self.fn.last_is_ret():   # no jump needed right after a return
            self.emit('jmp', end_l)
        self.label(else_l)
        self.gen_stmt(s.els)
        self.label(end_l)

    def stmt_WhileStmt(self, s):
        n = self.gen.labels.new('while')
        cond_l, end_l = f"while_{n}_cond", f"while_{n}_end"
        self.label(cond_l)
        c = self.gen_expr(s.cond)
        self.emit('bz', c, end_l, comment="loop condition false -> exit")
        self.loops.append((cond_l, end_l))
        self.gen_stmt(s.body)
        self.loops.pop()
        self.emit('jmp', cond_l)
        self.label(end_l)

    def stmt_ForStmt(self, s):
        n = self.gen.labels.new('for')
        cond_l, upd_l, end_l = f"for_{n}_cond", f"for_{n}_update", f"for_{n}_end"
        if s.init is not None:
            self.gen_expr(s.init)
        self.label(cond_l)
        if s.cond is not None:
            self.stmt_base = self.temp_count
            c = self.gen_expr(s.cond)
            self.emit('bz', c, end_l, comment="loop condition false -> exit")
        self.loops.append((upd_l, end_l))
        self.gen_stmt(s.body)
        self.loops.pop()
        self.label(upd_l)
        if s.update is not None:
            self.stmt_base = self.temp_count
            self.gen_expr(s.update)
        self.emit('jmp', cond_l)
        self.label(end_l)

    def stmt_BreakStmt(self, s):
        if not self.loops:
            raise CodegenError(f"line {s.line_start}: 'break' outside of a loop")
        self.emit('jmp', self.loops[-1][1], comment="break")

    def stmt_ContinueStmt(self, s):
        if not self.loops:
            raise CodegenError(f"line {s.line_start}: 'continue' outside of a loop")
        self.emit('jmp', self.loops[-1][0], comment="continue")

    def stmt_ReturnStmt(self, s):
        if s.value is not None:
            r = self.gen_expr(s.value)
            r = self.convert(r, s.value.type, self.return_type)
            self.emit('move', 'a0', r, comment="return value")
        self.emit('ret')

    # ---- expressions -----------------------------------------------------
    def gen_expr(self, e):
        handler = getattr(self, 'expr_' + type(e).__name__, None)
        if handler is None:
            raise CodegenError(f"no code generation rule for {type(e).__name__}")
        before = self.temp_count
        r = handler(e)
        # Every temporary this expression created, other than its result, has
        # been consumed; such temporaries are not saved around later calls.
        for i in range(before, self.temp_count):
            t = f"t{i}"
            if t != r:
                self.dead.add(t)
        return r

    def expr_ConstExpr(self, e):
        if e.kind == 'int':
            return self.const_int(e.value)
        if e.kind == 'float':
            return self.const_float(e.value)
        if e.kind == 'true':
            return self.const_int(1)
        if e.kind == 'false':
            return self.const_int(0)
        if e.kind == 'null':
            return self.const_int(NULL_REF)
        raise CodegenError(f"line {e.line_start}: string constants are not supported")

    def expr_VarExpr(self, e):
        return self.reg_of[e.id]

    def expr_ThisExpr(self, e):
        return 'a0'

    def expr_SuperExpr(self, e):
        return 'a0'                     # same object, viewed as the superclass

    def expr_ClassRefExpr(self, e):
        return None                     # only ever the base of a static access

    def expr_UnaryExpr(self, e):
        v = self.gen_expr(e.operand)
        r = self.new_temp()
        if e.op == 'uminus':
            if e.type == T_FLOAT:
                z = self.const_float(0.0)
                self.emit('fsub', r, z, v)
            else:
                z = self.const_int(0)
                self.emit('isub', r, z, v)
        else:                           # 'neg': !x == 1 - x
            one = self.const_int(1)
            self.emit('isub', r, one, v)
        return r

    ARITH = {'add': 'add', 'sub': 'sub', 'mul': 'mul', 'div': 'div'}
    COMPARE = {'lt': 'lt', 'leq': 'leq', 'gt': 'gt', 'geq': 'geq'}

    def expr_BinaryExpr(self, e):
        if e.op in ('and', 'or'):
            return self.short_circuit(e)

        lt, rt = e.left.type, e.right.type
        left = self.gen_expr(e.left)
        right = self.gen_expr(e.right)
        use_float = lt == T_FLOAT or rt == T_FLOAT
        if use_float:
            left = self.convert(left, lt, T_FLOAT)
            right = self.convert(right, rt, T_FLOAT)
        p = 'f' if use_float else 'i'

        r = self.new_temp()
        if e.op in self.ARITH:
            self.emit(p + self.ARITH[e.op], r, left, right)
        elif e.op in self.COMPARE:
            self.emit(p + self.COMPARE[e.op], r, left, right)
        elif e.op in ('eq', 'neq'):
            
            le = self.new_temp()
            self.emit(p + 'geq', r, left, right)
            self.emit(p + 'leq', le, left, right)
            self.emit('imul', r, r, le, comment="1 if equal")
            if e.op == 'neq':
                one = self.const_int(1)
                self.emit('isub', r, one, r, comment="1 if not equal")
        else:
            raise CodegenError(f"unknown binary operator {e.op}")
        return r

    def short_circuit(self, e):
        n = self.gen.labels.new(e.op)
        end_l = f"{e.op}_{n}_end"
        r = self.new_temp()
        left = self.gen_expr(e.left)
        self.emit('move', r, left)
        # &&: false left decides; ||: true left decides
        self.emit('bz' if e.op == 'and' else 'bnz', r, end_l, comment="short circuit")
        right = self.gen_expr(e.right)
        self.emit('move', r, right)
        self.label(end_l)
        return r

    # lvalues: ('reg', r) for variables, ('heap', base, offset) for fields
    def lvalue(self, e):
        if isinstance(e, ast.VarExpr):
            return ('reg', self.reg_of[e.id])
        if isinstance(e, ast.FieldAccessExpr):
            return ('heap',) + self.field_address(e)
        raise CodegenError(f"line {e.line_start}: not an assignable expression")

    def field_address(self, e):
        if e.field_id in self.gen.layout.static_offset:
            base = 'sap'
            off = self.gen.layout.static_offset[e.field_id]
        else:
            base = self.gen_expr(e.base)
            off = self.gen.layout.instance_offset[e.field_id]
        o = self.new_temp()
        self.emit('move_immed_i', o, off, comment=f"offset of field {e.name}")
        return base, o

    def load(self, loc):
        if loc[0] == 'reg':
            return loc[1]
        r = self.new_temp()
        self.emit('hload', r, loc[1], loc[2])
        return r

    def store(self, loc, value, what):
        if loc[0] == 'reg':
            self.emit('move', loc[1], value, comment=f"store into {what}")
        else:
            self.emit('hstore', loc[1], loc[2], value, comment=f"store into {what}")

    def expr_AssignExpr(self, e):
        loc = self.lvalue(e.left)
        v = self.gen_expr(e.right)
        v = self.convert(v, e.right.type, e.left.type)
        self.store(loc, v, e.left)
        return v

    def expr_AutoExpr(self, e):
        loc = self.lvalue(e.operand)
        old = self.load(loc)
        is_float = e.operand.type == T_FLOAT
        one = self.const_float(1.0) if is_float else self.const_int(1)
        new = self.new_temp()
        op = ('f' if is_float else 'i') + ('add' if e.op == 'inc' else 'sub')
        self.emit(op, new, old, one)
        result = new
        if e.when == 'post':
            result = old
            if loc[0] == 'reg':         # old value lives in the variable itself
                result = self.new_temp()
                self.emit('move', result, old, comment="value before update")
        self.store(loc, new, e.operand)
        return result

    def expr_FieldAccessExpr(self, e):
        return self.load(('heap',) + self.field_address(e))

    def call_sequence(self, target, values, live_temps, comment):
        """values[i] goes to a<i>. live_temps: temporaries to preserve."""
        # A value already in its own target register needs no move; any other
        # value in an argument register is copied first so no move clobbers it.
        moves = []
        for i, r in enumerate(values):
            dest = f"a{i}"
            if r.startswith('a') and r != dest:
                t = self.new_temp()
                self.emit('move', t, r)
                r = t
            moves.append((dest, r))
        saved = [f"a{i}" for i in range(self.num_arg_regs)] + live_temps
        for r in saved:
            self.emit('save', r)
        for dest, r in moves:
            if dest != r:
                self.emit('move', dest, r)
        self.emit('call', target, comment=comment)
        return saved

    def restore_all(self, saved):
        for r in reversed(saved):
            self.emit('restore', r)

    def live_before(self, count):
        """Temporaries that hold a value needed after a call starting at temp
        number 'count': the locals, plus the pending values of the current
        statement (already computed operands, field offsets, ...). Temporaries
        of earlier statements or of finished subexpressions are dead, and may
        never have been written (e.g. in a branch that was not taken)."""
        live = [f"t{i}" for i in range(self.num_locals)]
        live += [f"t{i}" for i in range(max(self.stmt_base, self.num_locals), count)
                 if f"t{i}" not in self.dead]
        return live

    def expr_MethodCallExpr(self, e):
        start = self.temp_count
        m = self.gen.methods[e.method_id]
        values = []
        if m.applicability != 'static':
            values.append(self.gen_expr(e.base))       # the object goes in a0
        for a, ft in zip(e.args, formal_types(m)):
            values.append(self.convert(self.gen_expr(a), a.type, ft))
        saved = self.call_sequence(method_label(m), values, self.live_before(start),
                                   f"{m.containing_class}.{m.name}")
        result = None
        if m.return_type != T_VOID:
            result = self.new_temp()
            self.emit('move', result, 'a0', comment="return value")
        self.restore_all(saved)
        if m.id < 0:
            self.gen.used_builtins[m.id] = m
        return result

    def expr_NewObjectExpr(self, e):
        start = self.temp_count
        size = self.gen.layout.size.get(e.class_name, 0)
        n = self.const_int(size)
        obj = self.new_temp()
        self.emit('halloc', obj, n, comment=f"new {e.class_name}: {size} cells")
        if e.constructor_id is not None:
            c = self.gen.constructors[e.constructor_id]
            values = [obj]
            for a, ft in zip(e.args, formal_types(c)):
                values.append(self.convert(self.gen_expr(a), a.type, ft))
            # obj must survive the call along with everything live before it
            saved = self.call_sequence(constructor_label(c), values,
                                       self.live_before(start) + [obj],
                                       f"initializer of {e.class_name}")
            self.restore_all(saved)
        return obj


def float_literal(value):
    """Positional notation (0.00001, not 1e-05) for move_immed_f."""
    text = format(Decimal(repr(float(value))), 'f')
    return text if '.' in text else text + '.0'


class ProgramGen:
    def __init__(self):
        self.layout = Layout()
        self.labels = Labels()
        self.methods = {}
        self.constructors = {}
        self.used_builtins = {}
        for cr in ast.class_table.values():
            for m in cr.methods:
                self.methods[m.id] = m
            for c in cr.constructors:
                self.constructors[c.id] = c

    def run(self):
        prog = am.Program()
        prog.static_size = self.layout.static_count
        for cr in ast.class_table.values():
            if cr.name in ast.BUILTIN_CLASSES:
                continue
            prog.add_header(f"Class {cr.name}")
            for c in cr.constructors:
                g = FunctionGen(self, cr, c, constructor_label(c), False, T_VOID,
                                f"constructor {cr.name} (id {c.id})")
                prog.add_function(g.run())
            for m in cr.methods:
                g = FunctionGen(self, cr, m, method_label(m), m.applicability == 'static',
                                m.return_type, f"method {cr.name}.{m.name} (id {m.id})")
                prog.add_function(g.run())
        if self.used_builtins:
            # The machine has no I/O instructions, so In/Out are empty stubs.
            prog.add_header("Built-in classes In / Out (stubs)")
            for m in sorted(self.used_builtins.values(), key=lambda m: -m.id):
                fn = am.Function(method_label(m), f"built-in {m.containing_class}.{m.name}")
                fn.emit('ret')
                prog.add_function(fn)
        return prog


def generate_program():
    """Returns an am.Program for the (type-correct) class table."""
    return ProgramGen().run()
