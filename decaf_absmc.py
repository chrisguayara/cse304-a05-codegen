"""
CSE 304 Assignment 5
Authors: Christopher Guayara (cguayara  112881441), Kushagra Taneja (kutaneja 116646299)

Abstract machine: instruction, label and comment records, functions, and the
whole program, with printing in the format the handout asks for:
  * one instruction per line: opcode, a space, comma-separated arguments
  * every label on a line of its own, followed by ':'
  * '#' comments at the end of an instruction or on a line of their own
  * the functions first, then a single '.static_data n' directive
"""

INDENT = '    '


class Instr:
    def __init__(self, opcode, args, comment=None):
        self.opcode = opcode
        self.args = [str(a) for a in args]
        self.comment = comment

    def __str__(self):
        text = INDENT + self.opcode
        if self.args:
            text += ' ' + ', '.join(self.args)
        if self.comment:
            text += '    # ' + self.comment
        return text


class Label:
    def __init__(self, name):
        self.name = name

    def __str__(self):
        return f"{self.name}:"


class Comment:
    def __init__(self, text):
        self.text = text

    def __str__(self):
        return f"# {self.text}"


class Function:
    """A label (entry point) followed by the instructions of its body."""
    def __init__(self, label, title=None):
        self.label = label
        self.title = title            # printed as a comment above the function
        self.items = []

    def emit(self, opcode, *args, comment=None):
        self.items.append(Instr(opcode, args, comment))

    def label_here(self, name):
        self.items.append(Label(name))

    def comment(self, text):
        self.items.append(Comment(text))

    def last_is_ret(self):
        """True if the body already ends in 'ret' with no label after it."""
        return bool(self.items) and isinstance(self.items[-1], Instr) \
            and self.items[-1].opcode == 'ret'

    def __str__(self):
        lines = []
        if self.title:
            lines.append(f"# {self.title}")
        lines.append(f"{self.label}:")
        lines += [str(i) for i in self.items]
        return '\n'.join(lines)


class Program:
    def __init__(self):
        self.sections = []            # Function objects or header comments (str)
        self.static_size = 0

    def add_header(self, text):
        self.sections.append(text)

    def add_function(self, fn):
        self.sections.append(fn)

    def __str__(self):
        parts = []
        for s in self.sections:
            parts.append(f"# {'=' * 10} {s} {'=' * 10}" if isinstance(s, str) else str(s))
        parts.append(f".static_data {self.static_size}")
        return '\n\n'.join(parts) + '\n'

    def write(self, path):
        with open(path, 'w') as f:
            f.write(str(self))
