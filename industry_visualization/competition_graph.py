"""
竞争关系网络可视化
"""
import plotly.graph_objects as go
import networkx as nx
from typing import Dict, List


class CompetitionGraphVisualizer:
    """竞争网络可视化器"""

    def __init__(self, graph):
        """
        初始化

        Args:
            graph: NetworkX图对象
        """
        self.graph = graph

    def create_competition_network(self, company_ids: List[str] = None) -> go.Figure:
        """
        创建竞争关系网络

        Args:
            company_ids: 要显示的公司ID列表

        Returns:
            Plotly图表对象
        """
        # 筛选公司节点
        if company_ids:
            nodes = [n for n in self.graph.nodes() if n in company_ids]
        else:
            nodes = [n for n, d in self.graph.nodes(data=True)
                    if d.get('type') == 'company']

        if not nodes:
            fig = go.Figure()
            fig.add_annotation(
                text="无竞争关系数据",
                xref="paper", yref="paper",
                x=0.5, y=0.5, showarrow=False
            )
            return fig

        # 创建子图
        subgraph = self.graph.subgraph(nodes)

        # 固定种子：同一输入得到相同布局
        pos = nx.spring_layout(subgraph, k=0.5, iterations=50, seed=20261022)

        # 创建边
        edge_trace = self._create_edges(subgraph, pos)

        # 创建节点
        node_trace = self._create_nodes(subgraph, pos)

        fig = go.Figure(data=[edge_trace, node_trace])

        fig.update_layout(
            title="竞争关系网络",
            showlegend=False,
            hovermode='closest',
            height=600,
            xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
            yaxis=dict(showgrid=False, zeroline=False, showticklabels=False)
        )

        return fig

    def _create_edges(self, graph: nx.Graph, pos: Dict) -> go.Scatter:
        """创建边"""
        edge_x = []
        edge_y = []

        for edge in graph.edges():
            x0, y0 = pos[edge[0]]
            x1, y1 = pos[edge[1]]
            edge_x.extend([x0, x1, None])
            edge_y.extend([y0, y1, None])

        return go.Scatter(
            x=edge_x, y=edge_y,
            line=dict(width=1, color='#888'),
            hoverinfo='none',
            mode='lines'
        )

    def _create_nodes(self, graph: nx.Graph, pos: Dict) -> go.Scatter:
        """创建节点"""
        node_x = []
        node_y = []
        node_text = []
        node_size = []

        for node in graph.nodes():
            x, y = pos[node]
            node_x.append(x)
            node_y.append(y)

            node_data = graph.nodes[node]
            name = node_data.get('name', node)
            node_text.append(name)

            # 根据PageRank调整大小
            pagerank = node_data.get('pagerank', 0.1)
            node_size.append(pagerank * 500)

        return go.Scatter(
            x=node_x, y=node_y,
            mode='markers+text',
            text=node_text,
            textposition="bottom center",
            hoverinfo='text',
            marker=dict(
                size=node_size,
                color='#3498db',
                line=dict(width=2, color='white')
            )
        )


# Visual encoding of review state. Candidates and inferences stay visible but
# are never drawn like accepted relations.
EDGE_STYLE = {
    'human_approved': {'dash': 'solid', 'width': 3.0, 'opacity': 1.0, 'label': '人工已审核'},
    'auto_accepted': {'dash': 'solid', 'width': 2.0, 'opacity': 0.9, 'label': '规则自动接受'},
    'candidate': {'dash': 'dash', 'width': 1.2, 'opacity': 0.55, 'label': '候选（待审核）'},
}
INFERRED_STYLE = {'dash': 'dot', 'width': 1.2, 'opacity': 0.55, 'label': '程序推断（待核查）'}
TYPE_COLOR = {
    'COMPETES_WITH': '#d62728', 'SERVES': '#1f77b4', 'SUPPLIES': '#17becf', 'COOPERATES_WITH': '#2ca02c',
    'PRODUCES': '#9467bd', 'LOCATED_IN': '#8c564b', 'HAS_RISK': '#ff7f0e', 'INVESTS_IN': '#e377c2',
    'AFFECTS': '#7f7f7f', 'BELONGS_TO': '#bcbd22',
}
NODE_COLOR = {'company': '#1f3b73', 'product': '#9467bd', 'region': '#8c564b', 'risk': '#ff7f0e', 'industry': '#bcbd22', 'policy': '#7f7f7f'}
NODE_SIZE_NOTE = '节点大小 = 当前筛选图中的关联关系数（度），仅表示连接数量，不表示规模或市场份额'


def edge_style(edge):
    style = INFERRED_STYLE if edge['inference_kind'] == 'inferred' else EDGE_STYLE[edge['review_status']]
    return {**style, 'color': TYPE_COLOR.get(edge['relation_type'], '#555555')}


def network_figure(view):
    """Plotly figure from IndustryGraph.subgraph(); positions come from the snapshot.

    Each edge gets one line trace and one selectable midpoint marker whose
    customdata is the relation_id. Nodes carry their entity_id.
    """
    nodes = {node['entity_id']: node for node in view['nodes']}
    figure = go.Figure()
    midpoints = {'x': [], 'y': [], 'id': [], 'text': []}
    for edge in view['edges']:
        style = edge_style(edge)
        (x0, y0), (x1, y1) = nodes[edge['subject_id']]['position'], nodes[edge['object_id']]['position']
        figure.add_trace(go.Scatter(
            x=[x0, x1], y=[y0, y1], mode='lines', hoverinfo='skip', showlegend=False,
            line={'dash': style['dash'], 'width': style['width'], 'color': style['color']}, opacity=style['opacity'],
        ))
        midpoints['x'].append((x0 + x1) / 2)
        midpoints['y'].append((y0 + y1) / 2)
        midpoints['id'].append(edge['relation_id'])
        midpoints['text'].append(f"{edge['relation_type']} · {style['label']} · 证据 {len(edge['evidence'])} 条")
    figure.add_trace(go.Scatter(
        x=midpoints['x'], y=midpoints['y'], mode='markers', name='relations', customdata=midpoints['id'],
        hovertext=midpoints['text'], hoverinfo='text', marker={'size': 9, 'color': 'rgba(80,80,80,0.35)', 'symbol': 'diamond'},
    ))
    ordered = sorted(nodes.values(), key=lambda n: n['entity_id'])
    figure.add_trace(go.Scatter(
        x=[n['position'][0] for n in ordered], y=[n['position'][1] for n in ordered], mode='markers+text', name='entities',
        customdata=[n['entity_id'] for n in ordered], text=[n['name'] for n in ordered], textposition='bottom center',
        hovertext=[f"{n['name']}（{n['entity_type']}）· {n['visible_state'] if n['visible_relation_count'] == 0 else str(n['visible_relation_count']) + ' 条关系'}" for n in ordered],
        hoverinfo='text',
        marker={'size': [12 + 3 * min(n['visible_relation_count'], 12) for n in ordered], 'color': [NODE_COLOR.get(n['entity_type'], '#999999') for n in ordered],
                'line': {'width': [3 if n['is_research_company'] else 1 for n in ordered], 'color': 'white'}},
    ))
    figure.update_layout(
        height=620, showlegend=False, hovermode='closest', clickmode='event+select',
        xaxis={'showgrid': False, 'zeroline': False, 'showticklabels': False},
        yaxis={'showgrid': False, 'zeroline': False, 'showticklabels': False},
        margin={'l': 10, 'r': 10, 't': 30, 'b': 10},
    )
    return figure


def legend_rows():
    rows = [{'状态': style['label'], '线型': style['dash']} for style in EDGE_STYLE.values()]
    rows.append({'状态': INFERRED_STYLE['label'], '线型': INFERRED_STYLE['dash']})
    return rows


if __name__ == "__main__":
    print("竞争网络可视化模块已加载")
