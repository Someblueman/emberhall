"""Shared proof replay for exact Boolean/Farkas/RUP certificates.

The inference primitives (``BooleanDiagrams`` and ``Propagation``) are the
single shared implementation. Domain adapters rebuild their own mathematical
premises and keep their own clause validation and RUP loops; see README.md.
"""

from __future__ import annotations


class BooleanDiagrams:
    """Reduced ordered decision diagrams certify Boolean tautologies exactly."""

    def __init__(self, definitions):
        self.definitions = definitions
        self.nodes, self.unique, self.values = [None, None], {}, {}
        self.negated, self.applied = {0: 1, 1: 0}, {}

    def node(self, v, low, high):
        if low == high:
            return low
        key = v, low, high
        if key not in self.unique:
            self.unique[key] = len(self.nodes)
            self.nodes.append(key)
        return self.unique[key]

    def negate(self, a):
        if a not in self.negated:
            v, low, high = self.nodes[a]
            self.negated[a] = self.node(v, self.negate(low), self.negate(high))
        return self.negated[a]

    def apply(self, op, a, b):
        a, b = sorted((a, b))
        key = op, a, b
        if key in self.applied:
            return self.applied[key]
        if op == "and" and a == 0:
            result = 0
        elif op == "or" and (a == 1 or b == 1):
            result = 1
        elif a == b:
            result = a
        elif (op == "and" and a == 1) or (op == "or" and a == 0):
            result = b
        else:
            av, al, ah = self.nodes[a]
            bv, bl, bh = self.nodes[b]
            v = min(av, bv)
            al, ah = (al, ah) if av == v else (a, a)
            bl, bh = (bl, bh) if bv == v else (b, b)
            result = self.node(v, self.apply(op, al, bl), self.apply(op, ah, bh))
        self.applied[key] = result
        return result

    def value(self, lit):
        if lit < 0:
            return self.negate(self.value(-lit))
        if lit == 1:
            return 1
        if lit not in self.values:
            if lit not in self.definitions:
                result = self.node(lit, 0, 1)
            else:
                op, args = self.definitions[lit]
                xs = [self.value(v) for v in args]
                if op == "iff":
                    a, b = xs
                    result = self.apply("or", self.apply("and", a, b),
                                        self.apply("and", self.negate(a), self.negate(b)))
                else:
                    result = 1 if op == "and" else 0
                    for v in xs:
                        result = self.apply(op, result, v)
            self.values[lit] = result
        return self.values[lit]

    def tautology(self, clause):
        result = 0
        for v in clause:
            result = self.apply("or", result, self.value(v))
        return result == 1


class Propagation:
    """Two watched literals implement reverse unit propagation (RUP)."""

    def __init__(self):
        self.clauses, self.positions, self.units, self.watch = [], [], [], {}
        self.empty = False

    def add(self, clause):
        clause = tuple(sorted(set(clause)))
        if any(-v in clause for v in clause):
            return
        k = len(self.clauses)
        self.clauses.append(clause)
        if not clause:
            self.empty = True
        if len(clause) < 2:
            self.units.extend(clause)
            self.positions.append(None)
        else:
            self.positions.append([0, 1])
            for v in clause[:2]:
                self.watch.setdefault(v, set()).add(k)

    def contradiction(self, assumed_clause):
        if self.empty:
            return True
        assigned = set()
        queue = self.units + [-v for v in assumed_clause]
        while queue:
            v = queue.pop()
            if v in assigned:
                continue
            if -v in assigned:
                return True
            assigned.add(v)
            for k in list(self.watch.get(-v, ())):
                clause, positions = self.clauses[k], self.positions[k]
                slot = 0 if clause[positions[0]] == -v else 1
                other = clause[positions[1 - slot]]
                if other in assigned:
                    continue
                replacement = next((j for j, x in enumerate(clause)
                                    if j not in positions and -x not in assigned), None)
                if replacement is not None:
                    self.watch[-v].remove(k)
                    self.watch.setdefault(clause[replacement], set()).add(k)
                    positions[slot] = replacement
                elif -other in assigned:
                    return True
                else:
                    queue.append(other)
        return False


def need(condition, message):
    if not condition:
        raise ValueError(message)


def literal(value, size):
    need(type(value) is int and 0 < abs(value) <= size, "invalid propositional literal")
    return value


def checked_clause(clause, size):
    """Shared clause validation helper for new adapters.

    Existing fair-division adapters keep their own local ``checked_clause``
    closures (see README.md) and do not call this function; it is provided
    so a new importer does not copy the validation logic.
    """
    need(isinstance(clause, list), "proof clauses must be lists")
    return tuple(literal(v, size) for v in clause)


def verify_rup_steps(propagation, proof, checker):
    """Shared RUP replay helper for new adapters.

    ``checker(clause, index)`` must raise on an unjustified step. Existing
    adapters keep their own local RUP loops and do not call this function.
    """
    need(proof and proof[-1] == [], "proof must conclude with the empty clause")
    for k, clause in enumerate(proof):
        clause = checker(clause, k)
        need(propagation.contradiction(clause), f"RUP step {k} is not justified")
        propagation.add(clause)
    return {"RUP_steps": len(proof)}
