"""
discovery.py - process discovery algorithms from the process mining class.

Input everywhere: an event LOG = a multiset of TRACES.
We store it as a Counter: {("a","b","c","d"): 3, ("a","c","b","d"): 2, ...}
(trace as a tuple of activity names -> how many cases have exactly this trace).

What is in this file:
  1. footprint()          - the relations  >  ->  <-  ||  #
  2. alpha()              - the Alpha algorithm (van der Aalst)
  3. alpha_plus()         - Alpha+ : also finds loops of length 1 and 2
  4. inductive_miner()    - the Inductive Miner (IM): log -> process tree
     tree_to_petri_net()  - process tree -> Petri net
  5. PetriNet, replay (fitness) and a simple drawing layout

No external libraries: every step can be explained in class.
"""
from collections import Counter, defaultdict
from itertools import count


# =====================================================================
# Petri net
# =====================================================================
class PetriNet:
    """Places (circles), transitions (boxes) and arcs between them.
    A transition with label None is a silent (tau) transition."""

    def __init__(self):
        self.places = {}        # id -> name shown in the UI
        self.transitions = {}   # id -> activity label, or None for tau
        self.arcs = set()       # (from_id, to_id)
        self.source = None      # the start place (gets 1 token)
        self.sink = None        # the end place
        self._ids = count(1)

    def add_place(self, name=""):
        pid = f"p{next(self._ids)}"
        self.places[pid] = name
        return pid

    def add_transition(self, label):
        tid = f"t{next(self._ids)}"
        self.transitions[tid] = label
        return tid

    def add_arc(self, a, b):
        self.arcs.add((a, b))

    def preset(self, node):
        return {a for a, b in self.arcs if b == node}

    def postset(self, node):
        return {b for a, b in self.arcs if a == node}

    def reduce_silent(self):
        """Remove a tau transition t when p -> t -> q is just a 'pipe':
        p has no other output and q has no other input. Then p and q
        mean the same thing, so we merge them. The behaviour stays the same."""
        changed = True
        while changed:
            changed = False
            for t, label in list(self.transitions.items()):
                if label is not None:
                    continue
                pre, post = self.preset(t), self.postset(t)
                if len(pre) != 1 or len(post) != 1:
                    continue
                p, q = next(iter(pre)), next(iter(post))
                if p == q or self.postset(p) != {t} or self.preset(q) != {t}:
                    continue
                # merge p into q
                del self.transitions[t]
                self.arcs = {(a, b) for a, b in self.arcs if t not in (a, b)}
                self.arcs = {(a, q if b == p else b) for a, b in self.arcs}
                del self.places[p]
                if self.source == p:
                    self.source = q
                    self.places[q] = "start"
                changed = True
                break

    def to_dict(self, letters=None):
        """JSON for the browser, with x/y positions for drawing."""
        nodes, edges = layout(self)
        for n in nodes:
            if n["kind"] == "transition" and n["label"] is not None and letters:
                n["letter"] = letters.get(n["label"])
        return {"nodes": nodes, "edges": edges,
                "places": len(self.places), "transitions": len(self.transitions),
                "silent": sum(1 for l in self.transitions.values() if l is None),
                "arcs": len(self.arcs)}


# =====================================================================
# 1. Footprint (log-based ordering relations)
# =====================================================================
def directly_follows(log):
    """a > b  iff  somewhere in the log, b comes right after a."""
    df = Counter()
    for trace, n in log.items():
        for a, b in zip(trace, trace[1:]):
            df[(a, b)] += n
    return df


def activities_of(log):
    seen = []
    for trace in log:
        for a in trace:
            if a not in seen:
                seen.append(a)
    return seen


def footprint(log):
    """The footprint matrix: for each pair (a, b) one of  ->  <-  ||  #"""
    acts = activities_of(log)
    df = directly_follows(log)
    matrix = {}
    for a in acts:
        for b in acts:
            ab, ba = (a, b) in df, (b, a) in df
            matrix[(a, b)] = "||" if ab and ba else "->" if ab else "<-" if ba else "#"
    return acts, matrix


# =====================================================================
# 2. Alpha algorithm
# =====================================================================
def _alpha_core(log, causal, choice, title):
    """The 8 steps of the Alpha algorithm, given the relations to use.
    Returns (net, steps) where steps explains every set for the UI."""
    T_L = activities_of(log)
    T_I = [a for a in T_L if any(t and t[0] == a for t in log)]
    T_O = [a for a in T_L if any(t and t[-1] == a for t in log)]

    def ok(A, B):
        # every a in A causes every b in B; inside A (and inside B) all pairs are #
        return (all(causal(a, b) for a in A for b in B)
                and all(choice(x, y) for x in A for y in A)
                and all(choice(x, y) for x in B for y in B))

    # Step 4: X_L. Start with all pairs ({a},{b}) where a -> b, then keep
    # merging two pairs whenever the merged pair is still valid.
    X = {(frozenset([a]), frozenset([b])) for a in T_L for b in T_L if ok([a], [b])}
    work = list(X)
    while work:
        A1, B1 = work.pop()
        for A2, B2 in list(X):
            merged = (A1 | A2, B1 | B2)
            if merged not in X and ok(*merged):
                X.add(merged)
                work.append(merged)

    # Step 5: Y_L = only the maximal pairs (not contained in a bigger one).
    Y = [(A, B) for (A, B) in X
         if not any((A <= A2 and B <= B2) and (A, B) != (A2, B2) for (A2, B2) in X)]
    Y.sort(key=lambda ab: (sorted(ab[0]), sorted(ab[1])))

    # Steps 6-8: build the Petri net.
    net = PetriNet()
    trans = {a: net.add_transition(a) for a in T_L}
    net.source = net.add_place("start")   # i_L
    net.sink = net.add_place("end")       # o_L
    for a in T_I:
        net.add_arc(net.source, trans[a])
    for a in T_O:
        net.add_arc(trans[a], net.sink)
    for A, B in Y:
        p = net.add_place(f"({','.join(sorted(A))} ; {','.join(sorted(B))})")
        for a in A:
            net.add_arc(trans[a], p)
        for b in B:
            net.add_arc(p, trans[b])

    fmt = lambda s: "{" + ", ".join(sorted(s)) + "}"
    steps = [
        f"{title}",
        f"T_L = {fmt(T_L)}   (all activities)",
        f"T_I = {fmt(T_I)}   (first activities)",
        f"T_O = {fmt(T_O)}   (last activities)",
        f"X_L has {len(X)} pairs (A,B) with A -> B and # inside A and inside B",
        "Y_L (maximal pairs, one place each):",
    ] + [f"   p({fmt(A)}, {fmt(B)})" for A, B in Y]
    return net, steps


def alpha(log):
    """Classic Alpha algorithm on the directly-follows relation."""
    df = directly_follows(log)
    causal = lambda a, b: (a, b) in df and (b, a) not in df
    choice = lambda a, b: (a, b) not in df and (b, a) not in df
    return _alpha_core(log, causal, choice, "Alpha algorithm")


def alpha_plus(log):
    """Alpha+ = Alpha with two fixes:
    - length-1 loops (a a): take those activities out first, add them back at the end
    - length-2 loops (a b a): use the 'triangle' pattern so a and b are not seen as ||
    """
    df_full = directly_follows(log)
    L1L = sorted({a for (a, b) in df_full if a == b})        # activities with a > a

    # Remove length-1-loop activities from every trace.
    reduced = Counter()
    for trace, n in log.items():
        reduced[tuple(a for a in trace if a not in L1L)] += n
    reduced.pop((), None)

    df = directly_follows(reduced)
    triangle = set()                                          # a b a  ->  a /\ b
    for trace in reduced:
        for x, y, z in zip(trace, trace[1:], trace[2:]):
            if x == z and x != y:
                triangle.add((x, y))
    diamond = lambda a, b: (a, b) in triangle and (b, a) in triangle

    causal = lambda a, b: (a, b) in df and ((b, a) not in df or diamond(a, b))
    choice = lambda a, b: (a, b) not in df and (b, a) not in df
    net, steps = _alpha_core(reduced, causal, choice, "Alpha+ algorithm")

    pairs = sorted({tuple(sorted(p)) for p in triangle if diamond(*p)})
    steps.insert(1, f"Length-1 loops (a > a), taken out first: {{{', '.join(L1L)}}}")
    steps.insert(2, "Length-2 loops (a b a and b a b, so a <> b): "
                    + (", ".join(f"{a}<>{b}" for a, b in pairs) or "none"))

    # Put each length-1-loop activity back as a self-loop on the best place.
    for t in L1L:
        before = {a for (a, b) in df_full if b == t and a != t and a not in L1L}
        after = {b for (a, b) in df_full if a == t and b != t and b not in L1L}
        best, best_score = None, -1
        for p in net.places:
            ins = {net.transitions[x] for x in net.preset(p)}
            outs = {net.transitions[x] for x in net.postset(p)}
            score = len(ins & before) + len(outs & after)
            if ins == before and outs == after:
                score += 100                                  # exact match wins
            if p == net.source and not before:
                score += 1
            if p == net.sink and not after:
                score += 1
            if score > best_score:
                best, best_score = p, score
        tid = net.add_transition(t)
        net.add_arc(best, tid)
        net.add_arc(tid, best)
        steps.append(f"Added length-1 loop '{t}' as a self-loop on place {net.places[best] or best}")
    return net, steps


# =====================================================================
# 3. Inductive Miner (IM): log -> process tree -> Petri net
# =====================================================================
# A process tree node is a dict:
#   {"op": "act", "label": "a"}     an activity
#   {"op": "tau"}                   a silent step
#   {"op": "seq"|"xor"|"and"|"loop", "children": [...]}
#   loop children: [do, redo1, redo2, ...]
TAU = {"op": "tau"}
OP_SYMBOL = {"seq": "->", "xor": "X", "and": "+", "loop": "*"}


def _act(a):
    return {"op": "act", "label": a}


def tree_to_text(node):
    """Process tree in class notation, e.g.  ->( a, X( +( b, c ), e ), d )"""
    if node["op"] == "act":
        return node["label"]
    if node["op"] == "tau":
        return "tau"
    return f"{OP_SYMBOL[node['op']]}( " + ", ".join(tree_to_text(c) for c in node["children"]) + " )"


def _dfg(log):
    df = directly_follows(log)
    starts = {t[0] for t in log if t}
    ends = {t[-1] for t in log if t}
    return df, starts, ends


def _components(nodes, edges):
    """Connected components (ignoring arrow direction)."""
    nb = defaultdict(set)
    for a, b in edges:
        if a in nodes and b in nodes:
            nb[a].add(b)
            nb[b].add(a)
    seen, comps = set(), []
    for n in sorted(nodes):
        if n in seen:
            continue
        stack, comp = [n], set()
        while stack:
            x = stack.pop()
            if x in comp:
                continue
            comp.add(x)
            stack.extend(nb[x] - comp)
        seen |= comp
        comps.append(comp)
    return comps


def _reachable(acts, df):
    """reach[a] = every activity you can get to from a by following > arrows."""
    succ = defaultdict(set)
    for a, b in df:
        succ[a].add(b)
    reach = {}
    for a in acts:
        seen, stack = set(), list(succ[a])
        while stack:
            x = stack.pop()
            if x not in seen:
                seen.add(x)
                stack.extend(succ[x])
        reach[a] = seen
    return reach


def _xor_cut(acts, df, starts, ends):
    comps = _components(acts, df)
    return comps if len(comps) > 1 else None


def _seq_cut(acts, df, starts, ends):
    reach = _reachable(acts, df)
    # Put a and b in the same group if they reach each other, or neither reaches the other.
    parent = {a: a for a in acts}

    def find(x):
        while parent[x] != x:
            x = parent[x]
        return x
    acts_l = sorted(acts)
    for i, a in enumerate(acts_l):
        for b in acts_l[i + 1:]:
            ab, ba = b in reach[a], a in reach[b]
            if ab == ba:
                parent[find(a)] = find(b)
    groups = defaultdict(set)
    for a in acts:
        groups[find(a)].add(a)
    groups = list(groups.values())
    if len(groups) < 2:
        return None
    # Order: group X comes before Y if something in X reaches something in Y.
    groups.sort(key=lambda g: -len(set().union(*(reach[a] for a in g)) - g))
    for i, gi in enumerate(groups):
        for gj in groups[i + 1:]:
            for a in gi:
                for b in gj:
                    if b not in reach[a] or a in reach[b]:
                        return None
    return groups


def _and_cut(acts, df, starts, ends):
    # In the "negated" graph, a and b are linked unless a > b AND b > a.
    not_parallel = [(a, b) for a in acts for b in acts
                    if a != b and not ((a, b) in df and (b, a) in df)]
    comps = _components(acts, not_parallel)
    good = [c for c in comps if c & starts and c & ends]
    bad = [c for c in comps if not (c & starts and c & ends)]
    if not good:
        return None
    for c in bad:                      # a part with no start or no end joins another part
        good[0] |= c
    if len(good) < 2:
        return None
    # Every activity of one part must be directly followed by / follow every other part.
    for i, gi in enumerate(good):
        for gj in good[i + 1:]:
            if not all((a, b) in df and (b, a) in df for a in gi for b in gj):
                return None
    return good


def _loop_cut(acts, df, starts, ends):
    do = set(starts) | set(ends)
    rest = acts - do
    if not rest:
        return None
    redo = []
    for comp in _components(rest, df):
        ok = True
        for a, b in df:
            if a in do and b in comp and a not in ends:
                ok = False      # we enter the redo part from the middle of the body
            if a in comp and b in do and b not in starts:
                ok = False      # we leave the redo part into the middle of the body
        enters = any((e, c) in df for e in ends for c in comp)
        leaves = any((c, s) in df for c in comp for s in starts)
        for c in comp:
            if any((e, c) in df for e in ends) and not all((e, c) in df for e in ends):
                ok = False
            if any((c, s) in df for s in starts) and not all((c, s) in df for s in starts):
                ok = False
        if ok and enters and leaves:
            redo.append(comp)
        else:
            do |= comp
    return [do] + redo if redo else None


def _project(log, group):
    sub = Counter()
    for trace, n in log.items():
        sub[tuple(a for a in trace if a in group)] += n
    return sub


def _split(log, op, groups):
    """Cut the log into one sub-log per group."""
    if op == "xor":
        subs = [Counter() for _ in groups]
        for trace, n in log.items():
            i = next(k for k, g in enumerate(groups) if trace[0] in g)
            subs[i][tuple(a for a in trace if a in groups[i])] += n
        return subs
    if op in ("seq", "and"):
        return [_project(log, g) for g in groups]
    # loop: cut each trace into body pieces and redo pieces
    subs = [Counter() for _ in groups]
    where = {a: k for k, g in enumerate(groups) for a in g}
    for trace, n in log.items():
        piece, part = [], 0
        for a in trace:
            k = where.get(a, 0)
            if k != part:
                subs[part][tuple(piece)] += n
                if part != 0 and k != 0:
                    subs[0][()] += n           # redo -> redo: an empty body in between
                piece, part = [], k
            piece.append(a)
        subs[part][tuple(piece)] += n
    return subs


def _show_log(log, limit=4):
    items = sorted(log.items(), key=lambda kv: -kv[1])
    text = ", ".join(f"<{','.join(t)}>" + (f"^{n}" if n > 1 else "") for t, n in items[:limit])
    return "[" + text + (", ..." if len(items) > limit else "") + "]"


CUTS = [("xor", _xor_cut, "exclusive choice (X)"),
        ("seq", _seq_cut, "sequence (->)"),
        ("and", _and_cut, "parallel (+)"),
        ("loop", _loop_cut, "loop (*)")]


def _im(log, steps, depth):
    pad = "  " * depth
    empty = log.get((), 0)
    log = Counter({t: n for t, n in log.items() if t})
    if not log:
        return TAU
    if empty:                                        # some cases skip this part
        steps.append(f"{pad}{_show_log(log)} + {empty} empty trace(s): X( tau, ... )")
        return {"op": "xor", "children": [TAU, _im(log, steps, depth + 1)]}

    acts = set(activities_of(log))
    if len(acts) == 1:                               # base case: one activity
        a = next(iter(acts))
        if all(len(t) == 1 for t in log):
            steps.append(f"{pad}{_show_log(log)}: base case -> {a}")
            return _act(a)
        steps.append(f"{pad}{_show_log(log)}: {a} repeats -> *( {a}, tau )")
        return {"op": "loop", "children": [_act(a), TAU]}

    df, starts, ends = _dfg(log)
    for op, find_cut, name in CUTS:
        groups = find_cut(acts, df, starts, ends)
        if groups:
            # keep the do-part first for loops; sort the others for a stable display
            if op in ("xor", "and"):
                groups = sorted(groups, key=lambda g: sorted(g))
            steps.append(f"{pad}{_show_log(log)}: {name} cut  "
                         + "  |  ".join("{" + ",".join(sorted(g)) + "}" for g in groups))
            return {"op": op, "children": [_im(s, steps, depth + 1) for s in _split(log, op, groups)]}

    # Fall-through 1: "tau loop" - the trace starts over (end activity followed by start activity).
    split = Counter()
    for trace, n in log.items():
        piece = [trace[0]]
        for a, b in zip(trace, trace[1:]):
            if a in ends and b in starts:
                split[tuple(piece)] += n
                piece = []
            piece.append(b)
        split[tuple(piece)] += n
    if split != log:
        steps.append(f"{pad}{_show_log(log)}: no cut, but the trace restarts -> *( ..., tau )")
        return {"op": "loop", "children": [_im(split, steps, depth + 1), TAU]}

    # Fall-through 2: flower model - anything can happen in any order.
    steps.append(f"{pad}{_show_log(log)}: no cut found -> flower model")
    return {"op": "loop", "children": [TAU] + [_act(a) for a in sorted(acts)]}


def inductive_miner(log):
    """Inductive Miner: find a cut, split the log, repeat on each part."""
    steps = []
    tree = _im(Counter(log), steps, 0)
    return tree, steps


def tree_to_petri_net(tree):
    """Standard translation of a process tree to a Petri net."""
    net = PetriNet()
    net.source = net.add_place("start")
    net.sink = net.add_place("end")

    def build(node, p_in, p_out):
        op = node["op"]
        if op in ("act", "tau"):
            t = net.add_transition(node.get("label"))
            net.add_arc(p_in, t)
            net.add_arc(t, p_out)
        elif op == "xor":                       # each child between the same two places
            for c in node["children"]:
                build(c, p_in, p_out)
        elif op == "seq":                       # chain the children with new places
            kids = node["children"]
            current = p_in
            for i, c in enumerate(kids):
                nxt = p_out if i == len(kids) - 1 else net.add_place()
                build(c, current, nxt)
                current = nxt
        elif op == "and":                       # tau split ... children ... tau join
            split, join = net.add_transition(None), net.add_transition(None)
            net.add_arc(p_in, split)
            net.add_arc(join, p_out)
            for c in node["children"]:
                a, b = net.add_place(), net.add_place()
                net.add_arc(split, a)
                net.add_arc(b, join)
                build(c, a, b)
        elif op == "loop":                      # do from p1 to p2, redo from p2 back to p1
            p1, p2 = net.add_place(), net.add_place()
            enter, leave = net.add_transition(None), net.add_transition(None)
            net.add_arc(p_in, enter)
            net.add_arc(enter, p1)
            net.add_arc(p2, leave)
            net.add_arc(leave, p_out)
            build(node["children"][0], p1, p2)
            for redo in node["children"][1:]:
                build(redo, p2, p1)

    build(tree, net.source, net.sink)
    net.reduce_silent()
    return net


# =====================================================================
# 4. Fitness: can the net replay a trace? (token game, with tau moves)
# =====================================================================
def can_replay(net, trace, max_states=20000):
    """True if the net can go from [start] to [end] producing exactly this trace.
    We search over (marking, position in trace); tau transitions fire 'for free'."""
    pre = {t: net.preset(t) for t in net.transitions}
    post = {t: net.postset(t) for t in net.transitions}
    start = ((net.source, 1),)
    final = ((net.sink, 1),)
    limit = len(trace) + 3                      # stop unbounded nets from growing forever
    todo, seen = [(start, 0)], set()
    while todo and len(seen) < max_states:
        marking, i = todo.pop()
        if (marking, i) in seen:
            continue
        seen.add((marking, i))
        if i == len(trace) and marking == final:
            return True
        m = dict(marking)
        for t, label in net.transitions.items():
            if not all(m.get(p, 0) > 0 for p in pre[t]):
                continue                        # not enabled
            if label is None:
                nxt_i = i
            elif i < len(trace) and label == trace[i]:
                nxt_i = i + 1
            else:
                continue
            m2 = dict(m)
            for p in pre[t]:
                m2[p] -= 1
            for p in post[t]:
                m2[p] = m2.get(p, 0) + 1
            if any(v > limit for v in m2.values()):
                continue
            todo.append((tuple(sorted((p, v) for p, v in m2.items() if v)), nxt_i))
    return False


def workflow_net_problems(net):
    """A good process model is a WORKFLOW NET: one start place, one end place,
    and every place/transition lies on a path from start to end.
    Returns a list of problems (empty list = it is a workflow net)."""
    problems = []
    name = lambda n: net.transitions.get(n) or ("tau" if n in net.transitions else net.places.get(n) or n)
    for t in net.transitions:
        if not net.preset(t):
            problems.append(f"Transition '{name(t)}' has no input place: it can fire at any moment.")
        if not net.postset(t):
            problems.append(f"Transition '{name(t)}' has no output place.")

    def reach(start, forward=True):
        seen, stack = set(), [start]
        while stack:
            n = stack.pop()
            if n in seen:
                continue
            seen.add(n)
            stack.extend(net.postset(n) if forward else net.preset(n))
        return seen
    from_start, to_end = reach(net.source), reach(net.sink, forward=False)
    for n in list(net.places) + list(net.transitions):
        if n not in from_start or n not in to_end:
            msg = f"'{name(n)}' is not on a path from start to end."
            if not any(name(n) in p for p in problems):
                problems.append(msg)
    return problems


def fitness(net, log):
    """How many cases (and variants) the model can replay from start to end."""
    fit_cases = fit_variants = 0
    total = sum(log.values())
    per_variant = []
    for trace, n in log.items():
        ok = can_replay(net, trace)
        per_variant.append(ok)
        if ok:
            fit_cases += n
            fit_variants += 1
    return {"fitting_cases": fit_cases, "total_cases": total,
            "fitting_variants": fit_variants, "total_variants": len(log),
            "per_variant": per_variant}


# =====================================================================
# 5. Layout: give every node an x/y so the browser can draw it
# =====================================================================
def layout(net, dx=120, dy=80):
    """Simple layered layout, left to right:
    1. layer = longest path from the start place (ignoring loop-back arcs)
    2. order nodes inside a layer by the average position of their neighbours."""
    nodes = list(net.places) + list(net.transitions)
    succ = defaultdict(list)
    for a, b in sorted(net.arcs):
        succ[a].append(b)

    # Find back arcs with a depth-first search from the start place.
    back, state = set(), {}

    def dfs(n):
        state[n] = 1
        for m in succ[n]:
            if state.get(m) == 1:
                back.add((n, m))
            elif m not in state:
                dfs(m)
        state[n] = 2
    for root in [net.source] + nodes:
        if root is not None and root not in state:
            dfs(root)

    forward = [(a, b) for a, b in net.arcs if (a, b) not in back]
    indeg = Counter(b for a, b in forward)
    layer = {n: 0 for n in nodes}
    queue = [n for n in nodes if indeg[n] == 0]
    while queue:
        n = queue.pop(0)
        for a, b in forward:
            if a == n:
                layer[b] = max(layer[b], layer[n] + 1)
                indeg[b] -= 1
                if indeg[b] == 0:
                    queue.append(b)
    if net.sink in layer:                       # keep the end place on the far right
        layer[net.sink] = max(layer.values())

    layers = defaultdict(list)
    for n in nodes:
        layers[layer[n]].append(n)
    pos = {}
    for k in sorted(layers):
        for i, n in enumerate(layers[k]):
            pos[n] = i
    nb = defaultdict(list)
    for a, b in net.arcs:
        nb[a].append(b)
        nb[b].append(a)
    for _ in range(6):                          # barycenter sweeps
        for k in sorted(layers):
            layers[k].sort(key=lambda n: sum(pos[m] for m in nb[n]) / len(nb[n]) if nb[n] else pos[n])
            for i, n in enumerate(layers[k]):
                pos[n] = i

    height = max(len(v) for v in layers.values()) if layers else 1
    out = []
    for k, members in layers.items():
        offset = (height - len(members)) / 2
        for i, n in enumerate(members):
            is_place = n in net.places
            out.append({
                "id": n, "kind": "place" if is_place else "transition",
                "label": net.places[n] if is_place else net.transitions[n],
                "x": 40 + k * dx, "y": 60 + (i + offset) * dy,
                "source": n == net.source, "sink": n == net.sink,
            })
    edges = [{"from": a, "to": b, "back": (a, b) in back} for a, b in sorted(net.arcs)]
    return out, edges
