"""Offline event timeline with event_id selection and explicit planned status."""
import plotly.graph_objects as go


def event_figure(events):
    figure = go.Figure()
    for status, label, symbol in [('occurred', '已发生', 'circle'), ('planned', '计划', 'diamond-open')]:
        rows = [e for e in events if e['status'] == status and e.get('event_time')]
        figure.add_trace(go.Scatter(x=[e['event_time'] for e in rows], y=[e['event_type'] for e in rows], mode='markers',
                                   name=label, customdata=[e['event_id'] for e in rows],
                                   text=[f'{label} · {", ".join(e["subject_ids"])} · 影响不确定' for e in rows],
                                   hovertemplate='%{x}<br>%{text}<extra></extra>', marker={'symbol': symbol, 'size': 13}))
    figure.update_layout(height=420, xaxis_title='事件时间（计划日期可晚于研究截止）', yaxis_title='事件类型', clickmode='event+select')
    return figure
