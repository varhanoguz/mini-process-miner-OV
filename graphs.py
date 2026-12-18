"""Render observed relations and Inductive Miner models with stable internal IDs."""
from textwrap import wrap

import graphviz

from mining import ACT, CASE, TIME, duration

TEAL, INK, GRAY = "#008579", "#163451", "#7890a6"


def canvas(direction):
    g = graphviz.Digraph(graph_attr=dict(rankdir=direction, bgcolor="transparent",
                                         nodesep="0.42", ranksep="0.65", pad="0.22"))
    g.attr("node", shape="box", style="rounded,filled", fillcolor="#eff8ff", color="#aac7df",
           fontname="DejaVu Sans", fontsize="12", fontcolor=INK, margin="0.17,0.12")
    g.attr("edge", fontname="DejaVu Sans", fontsize="10", color=GRAY, fontcolor=INK, arrowsize=".7")
    return g


def label(value):
    return graphviz.escape("\n".join(wrap(value, 22)))


def endpoint(g, key, start):
    g.node(key, "", shape="circle" if start else "doublecircle", width=".26",
           style="filled", fillcolor=TEAL if start else INK, color="white")


def observed(log, edges, mode, metric, direction):
    g = canvas(direction)
    counts = log[ACT].value_counts()
    keys = {activity: f"a{i}" for i, activity in enumerate(counts.index)}
    freq, perf = mode == "Frequency", mode == "Performance"
    for activity, key in keys.items():
        caption = activity + (f" · {counts[activity]}" if freq else "")
        g.node(key, label(caption), fillcolor="#ccf3ea" if freq else "#eff8ff")
    for start, series in [(True, log.groupby(CASE)[ACT].first()),
                          (False, log.groupby(CASE)[ACT].last())]:
        end = "start" if start else "end"
        endpoint(g, end, start)
        for activity, n in series.value_counts().items():
            source, target = (end, keys[activity]) if start else (keys[activity], end)
            g.edge(source, target, label=str(n) if freq else "", style="dashed")
    maximum = edges[metric if perf else "count"].max() or 1
    for row in edges.itertuples():
        weight = getattr(row, metric) if perf else row.count
        ratio = weight / maximum
        color = ("#cf542b" if ratio >= .7 else "#de9741") if perf else TEAL
        g.edge(keys[row.activity], keys[row.target], color=color,
               label=duration(weight) if perf else str(weight),
               penwidth=str(1+4*ratio) if freq or perf else "1.4")
    return g


def discover(log, mode, direction):
    import pm4py
    from pm4py.objects.bpmn.obj import BPMN
    from pm4py.objects.log.obj import EventLog, Trace, Event

    traces = EventLog()
    for case, rows in log.groupby(CASE, sort=False):
        trace = Trace(attributes={"concept:name": case})
        for act, time in rows[[ACT, TIME]].itertuples(index=False, name=None):
            trace.append(Event({"concept:name": act, "time:timestamp": time.to_pydatetime()}))
        traces.append(trace)
    tree = pm4py.discover_process_tree_inductive(traces)
    g = canvas(direction)
    if mode == "BPMN":
        model = pm4py.convert_to_bpmn(tree)
        for node in model.get_nodes():
            key = str(id(node))
            if isinstance(node, (BPMN.StartEvent, BPMN.EndEvent)):
                endpoint(g, key, isinstance(node, BPMN.StartEvent))
            elif isinstance(node, BPMN.Gateway):
                symbol = "+" if isinstance(node, BPMN.ParallelGateway) else (
                    "○" if isinstance(node, BPMN.InclusiveGateway) else "×")
                g.node(key, symbol, shape="diamond", style="filled", fillcolor="#fff1d4")
            else:
                g.node(key, label(node.get_name()))
        for flow in model.get_flows():
            g.edge(str(id(flow.get_source())), str(id(flow.get_target())))
    elif mode == "Process Tree":
        pending = [tree]
        while pending:
            node = pending.pop()
            key = str(id(node))
            if node.operator is None:
                g.node(key, label(node.label or "τ"))
            else:
                symbol = {"X": "×", "->": "→"}.get(str(node.operator), str(node.operator))
                g.node(key, symbol, shape="circle", fillcolor="#fff1d4")
                for child in node.children:
                    g.edge(key, str(id(child)), dir="none")
                    pending.append(child)
    else:
        net, initial, final = pm4py.convert_to_petri_net(tree)
        for place in net.places:
            key = str(id(place))
            if place in initial or place in final:
                endpoint(g, key, place in initial)
            else:
                g.node(key, "", shape="circle", width=".25", color=GRAY, fillcolor="white")
        for transition in net.transitions:
            key = str(id(transition))
            if transition.label:
                g.node(key, label(transition.label), style="filled", fillcolor="#ccf3ea")
            else:
                g.node(key, "", width=".12", height=".4", style="filled", fillcolor=INK)
        for arc in net.arcs:
            g.edge(str(id(arc.source)), str(id(arc.target)))
    return g
