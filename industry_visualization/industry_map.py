"""
行业全景和产业链可视化
"""
import plotly.graph_objects as go
from typing import Dict, List
import networkx as nx


class IndustryMapVisualizer:
    """行业全景可视化器"""

    def __init__(self, graph_queries):
        """
        初始化

        Args:
            graph_queries: 图谱查询器
        """
        self.graph_queries = graph_queries

    def create_industry_chain_view(self) -> go.Figure:
        """
        创建产业链视图

        Returns:
            Plotly图表对象
        """
        try:
            chain = self.graph_queries.get_industry_chain()

            # 创建层级布局
            fig = go.Figure()

            # 上游
            upstream = chain.get('upstream', [])
            if upstream:
                self._add_layer(fig, upstream, y=2, layer_name="上游")

            # 中游
            midstream = chain.get('midstream', [])
            if midstream:
                self._add_layer(fig, midstream, y=1, layer_name="中游")

            # 下游
            downstream = chain.get('downstream', [])
            if downstream:
                self._add_layer(fig, downstream, y=0, layer_name="下游")

            fig.update_layout(
                title="产业链结构",
                showlegend=True,
                height=600,
                xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
                yaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
                hovermode='closest'
            )

            return fig

        except Exception as e:
            # 返回空图表
            fig = go.Figure()
            fig.add_annotation(
                text=f"产业链数据不可用",
                xref="paper", yref="paper",
                x=0.5, y=0.5, showarrow=False
            )
            return fig

    def _add_layer(
        self,
        fig: go.Figure,
        nodes: List[Dict],
        y: float,
        layer_name: str
    ):
        """添加一层节点"""
        x_positions = [i / (len(nodes) + 1) for i in range(1, len(nodes) + 1)]

        node_names = [node.get('name', node.get('id', '')) for node in nodes]

        fig.add_trace(go.Scatter(
            x=x_positions,
            y=[y] * len(nodes),
            mode='markers+text',
            name=layer_name,
            text=node_names,
            textposition="bottom center",
            marker=dict(
                size=20,
                color=self._get_layer_color(y)
            ),
            hovertext=[f"{layer_name}: {name}" for name in node_names],
            hoverinfo='text'
        ))

    def _get_layer_color(self, y: float) -> str:
        """获取层级颜色"""
        colors = {
            2: '#FF6B6B',  # 上游-红色
            1: '#4ECDC4',  # 中游-青色
            0: '#95E1D3'   # 下游-绿色
        }
        return colors.get(y, '#999999')


def chain_figure(chain):
    """Layered upstream → companies → products/downstream view from IndustryGraph.industry_chain().

    Empty layers are drawn as an explicit 资料不足 label, not silently omitted.
    """
    from .competition_graph import edge_style
    layers = [('upstream', '上游供应方', 3), ('midstream', '研究公司', 2), ('products', '产品', 1), ('downstream', '下游客户', 0)]
    positions, figure = {}, go.Figure()
    for key, title, y in layers:
        nodes = chain[key]['nodes']
        if not nodes:
            figure.add_annotation(x=0.5, y=y, text=f"{title}：{chain[key]['status']}", showarrow=False, font={'color': '#888888'})
            continue
        xs = [(index + 1) / (len(nodes) + 1) for index in range(len(nodes))]
        for node, x in zip(nodes, xs):
            positions[node['entity_id']] = (x, y)
        figure.add_trace(go.Scatter(
            x=xs, y=[y] * len(nodes), mode='markers+text', name=title, text=[n['name'] for n in nodes],
            customdata=[n['entity_id'] for n in nodes], textposition='bottom center', hoverinfo='text',
            hovertext=[f"{title}：{n['name']}" for n in nodes], marker={'size': 16},
        ))
    midpoints = {'x': [], 'y': [], 'id': []}
    for edge in chain['edges']:
        if edge['subject_id'] not in positions or edge['object_id'] not in positions:
            continue
        style = edge_style(edge)
        (x0, y0), (x1, y1) = positions[edge['subject_id']], positions[edge['object_id']]
        figure.add_trace(go.Scatter(x=[x0, x1], y=[y0, y1], mode='lines', showlegend=False, hoverinfo='skip',
                                    line={'dash': style['dash'], 'width': style['width'], 'color': style['color']}, opacity=style['opacity']))
        midpoints['x'].append((x0 + x1) / 2)
        midpoints['y'].append((y0 + y1) / 2)
        midpoints['id'].append(edge['relation_id'])
    figure.add_trace(go.Scatter(x=midpoints['x'], y=midpoints['y'], mode='markers', name='relations', customdata=midpoints['id'],
                                hoverinfo='skip', marker={'size': 8, 'symbol': 'diamond', 'color': 'rgba(80,80,80,0.35)'}, showlegend=False))
    figure.update_layout(height=560, clickmode='event+select', hovermode='closest',
                         xaxis={'showgrid': False, 'zeroline': False, 'showticklabels': False, 'range': [0, 1]},
                         yaxis={'showgrid': False, 'zeroline': False, 'tickvals': [y for _, _, y in layers], 'ticktext': [t for _, t, _ in layers]})
    return figure


if __name__ == "__main__":
    print("行业全景可视化模块已加载")
