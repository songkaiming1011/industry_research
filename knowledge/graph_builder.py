"""
知识图谱构建器
使用NetworkX构建可查询的知识图谱
"""
import networkx as nx
import pandas as pd
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple
import json
import pickle
from datetime import datetime


class KnowledgeGraphBuilder:
    """知识图谱构建器"""

    def __init__(self, data_dir: str = "data/industry"):
        """
        初始化图谱构建器

        Args:
            data_dir: 数据目录
        """
        self.data_dir = Path(data_dir)
        self.processed_dir = self.data_dir / "processed"
        self.snapshots_dir = self.data_dir / "snapshots"
        self.snapshots_dir.mkdir(parents=True, exist_ok=True)

        # 创建有向图
        self.graph = nx.DiGraph()

        # 无向关系类型（对称关系）
        self.undirected_relations = {'competitor', 'partner'}

    def build_graph_from_relations(
        self,
        relations_df: pd.DataFrame,
        entity_dictionary=None
    ) -> nx.DiGraph:
        """
        从关系表构建图谱

        Args:
            relations_df: 关系DataFrame
            entity_dictionary: 实体词典（可选）

        Returns:
            NetworkX图
        """
        print(f"开始构建知识图谱，共 {len(relations_df)} 条关系...")

        # 清空现有图
        self.graph.clear()

        # 添加节点和边
        for idx, row in relations_df.iterrows():
            # 添加主体节点
            self._add_node(
                row['subject_id'],
                row['subject_name'],
                row.get('subject_type', 'unknown'),
                entity_dictionary
            )

            # 添加客体节点
            self._add_node(
                row['object_id'],
                row['object_name'],
                row.get('object_type', 'unknown'),
                entity_dictionary
            )

            # 添加边
            self._add_edge(row)

        print(f"[OK] 图谱构建完成:")
        print(f"  - 节点数: {self.graph.number_of_nodes()}")
        print(f"  - 边数: {self.graph.number_of_edges()}")

        return self.graph

    def _add_node(
        self,
        node_id: str,
        node_name: str,
        node_type: str,
        entity_dictionary=None
    ):
        """
        添加节点

        Args:
            node_id: 节点ID
            node_name: 节点名称
            node_type: 节点类型
            entity_dictionary: 实体词典
        """
        if node_id in self.graph:
            return

        # 基础属性
        node_attrs = {
            'name': node_name,
            'type': node_type,
            'label': node_name
        }

        # 从实体词典获取额外信息
        if entity_dictionary:
            entity_info = entity_dictionary.get_entity_info(node_id, node_type)
            if entity_info:
                node_attrs.update(entity_info)

        self.graph.add_node(node_id, **node_attrs)

    def _add_edge(self, relation: pd.Series):
        """
        添加边

        Args:
            relation: 关系记录
        """
        subject_id = relation['subject_id']
        object_id = relation['object_id']
        relation_type = relation['relation_type']

        # 边属性
        edge_attrs = {
            'relation_type': relation_type,
            'confidence': relation.get('confidence', 0.0),
            'evidence_text': relation.get('evidence_text', ''),
            'evidence_chunk_id': relation.get('evidence_chunk_id', ''),
            'evidence_document_id': relation.get('evidence_document_id', ''),
            'evidence_page': relation.get('evidence_page', 0),
            'status': relation.get('status', 'candidate'),
            'label': relation_type
        }

        # 添加多个证据（如果有）
        if 'evidences' in relation and pd.notna(relation['evidences']):
            edge_attrs['evidences'] = relation['evidences']

        # 添加边
        self.graph.add_edge(subject_id, object_id, **edge_attrs)

        # 对于无向关系，添加反向边
        if relation_type in self.undirected_relations:
            self.graph.add_edge(object_id, subject_id, **edge_attrs)

    def filter_graph(
        self,
        node_types: List[str] = None,
        relation_types: List[str] = None,
        node_ids: List[str] = None,
        min_confidence: float = 0.0,
        status: List[str] = None
    ) -> nx.DiGraph:
        """
        过滤图谱

        Args:
            node_types: 节点类型过滤
            relation_types: 关系类型过滤
            node_ids: 节点ID过滤
            min_confidence: 最小置信度
            status: 关系状态过滤

        Returns:
            过滤后的子图
        """
        # 创建子图
        subgraph_nodes = set()
        subgraph_edges = []

        # 过滤边
        for u, v, data in self.graph.edges(data=True):
            # 置信度过滤
            if data.get('confidence', 0) < min_confidence:
                continue

            # 关系类型过滤
            if relation_types and data.get('relation_type') not in relation_types:
                continue

            # 状态过滤
            if status and data.get('status') not in status:
                continue

            # 节点类型过滤
            if node_types:
                u_type = self.graph.nodes[u].get('type')
                v_type = self.graph.nodes[v].get('type')
                if u_type not in node_types and v_type not in node_types:
                    continue

            # 节点ID过滤
            if node_ids and u not in node_ids and v not in node_ids:
                continue

            subgraph_nodes.add(u)
            subgraph_nodes.add(v)
            subgraph_edges.append((u, v))

        # Build from the matching edges only. An induced subgraph would bring
        # back excluded relations between the kept nodes.
        subgraph = nx.DiGraph()
        for node in sorted(subgraph_nodes):
            subgraph.add_node(node, **self.graph.nodes[node])
        for u, v in subgraph_edges:
            subgraph.add_edge(u, v, **self.graph.edges[u, v])

        return subgraph

    def calculate_centrality(self) -> Dict[str, Dict[str, float]]:
        """
        计算中心性指标

        Returns:
            中心性指标字典
        """
        print("计算中心性指标...")

        centrality = {}

        # 度中心性
        try:
            centrality['degree'] = nx.degree_centrality(self.graph)
            print(f"  [OK] 度中心性")
        except Exception as e:
            print(f"  [FAIL] 度中心性计算失败: {e}")
            centrality['degree'] = {}

        # 入度中心性
        try:
            centrality['in_degree'] = nx.in_degree_centrality(self.graph)
            print(f"  [OK] 入度中心性")
        except Exception as e:
            print(f"  [FAIL] 入度中心性计算失败: {e}")
            centrality['in_degree'] = {}

        # 出度中心性
        try:
            centrality['out_degree'] = nx.out_degree_centrality(self.graph)
            print(f"  [OK] 出度中心性")
        except Exception as e:
            print(f"  [FAIL] 出度中心性计算失败: {e}")
            centrality['out_degree'] = {}

        # PageRank
        try:
            centrality['pagerank'] = nx.pagerank(self.graph)
            print(f"  [OK] PageRank")
        except Exception as e:
            print(f"  [FAIL] PageRank计算失败: {e}")
            centrality['pagerank'] = {}

        # 将中心性添加为节点属性
        for metric_name, scores in centrality.items():
            nx.set_node_attributes(self.graph, scores, metric_name)

        return centrality

    def get_graph_statistics(self) -> Dict:
        """
        获取图谱统计信息

        Returns:
            统计信息字典
        """
        stats = {
            'nodes': self.graph.number_of_nodes(),
            'edges': self.graph.number_of_edges(),
            'density': nx.density(self.graph),
            'is_connected': nx.is_weakly_connected(self.graph),
        }

        # 按类型统计节点
        node_types = {}
        for node, data in self.graph.nodes(data=True):
            node_type = data.get('type', 'unknown')
            node_types[node_type] = node_types.get(node_type, 0) + 1
        stats['nodes_by_type'] = node_types

        # 按类型统计边
        edge_types = {}
        for u, v, data in self.graph.edges(data=True):
            edge_type = data.get('relation_type', 'unknown')
            edge_types[edge_type] = edge_types.get(edge_type, 0) + 1
        stats['edges_by_type'] = edge_types

        # 连通分量
        try:
            stats['weakly_connected_components'] = nx.number_weakly_connected_components(self.graph)
            stats['strongly_connected_components'] = nx.number_strongly_connected_components(self.graph)
        except:
            pass

        return stats

    def save_snapshot(self, filename: str = None) -> Tuple[str, str]:
        """
        保存图谱快照

        Args:
            filename: 文件名（不含扩展名）

        Returns:
            (pickle文件路径, json文件路径)
        """
        if filename is None:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"knowledge_graph_{timestamp}"

        # 保存为pickle（完整图对象）
        pickle_file = self.snapshots_dir / f"{filename}.pkl"
        with open(pickle_file, 'wb') as f:
            pickle.dump(self.graph, f)

        # 保存为JSON（可读格式）
        json_file = self.snapshots_dir / f"{filename}.json"
        graph_data = nx.node_link_data(self.graph)
        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump(graph_data, f, ensure_ascii=False, indent=2)

        print(f"[OK] 图谱快照已保存:")
        print(f"  - Pickle: {pickle_file}")
        print(f"  - JSON: {json_file}")

        return str(pickle_file), str(json_file)

    def load_snapshot(self, filename: str) -> nx.DiGraph:
        """
        加载图谱快照

        Args:
            filename: 文件路径或文件名

        Returns:
            NetworkX图
        """
        file_path = Path(filename)

        if not file_path.exists():
            # 尝试在snapshots目录查找
            file_path = self.snapshots_dir / filename

        if not file_path.exists():
            raise FileNotFoundError(f"图谱快照不存在: {filename}")

        # 根据扩展名选择加载方式
        if file_path.suffix == '.pkl':
            with open(file_path, 'rb') as f:
                self.graph = pickle.load(f)
        elif file_path.suffix == '.json':
            with open(file_path, 'r', encoding='utf-8') as f:
                graph_data = json.load(f)
                self.graph = nx.node_link_graph(graph_data)
        else:
            raise ValueError(f"不支持的文件格式: {file_path.suffix}")

        print(f"[OK] 图谱快照已加载: {filename}")
        print(f"  - 节点数: {self.graph.number_of_nodes()}")
        print(f"  - 边数: {self.graph.number_of_edges()}")

        return self.graph

    def export_for_visualization(self, format: str = 'pyvis') -> Dict:
        """
        导出可视化数据

        Args:
            format: 格式 (pyvis/plotly)

        Returns:
            可视化数据字典
        """
        if format == 'pyvis':
            return self._export_for_pyvis()
        elif format == 'plotly':
            return self._export_for_plotly()
        else:
            raise ValueError(f"不支持的格式: {format}")

    def _export_for_pyvis(self) -> Dict:
        """导出PyVis格式"""
        nodes = []
        edges = []

        # 节点
        for node_id, data in self.graph.nodes(data=True):
            node = {
                'id': node_id,
                'label': data.get('name', node_id),
                'title': self._create_node_tooltip(node_id, data),
                'group': data.get('type', 'unknown'),
                'size': data.get('pagerank', 0.1) * 100  # 使用PageRank调整大小
            }
            nodes.append(node)

        # 边
        for u, v, data in self.graph.edges(data=True):
            edge = {
                'from': u,
                'to': v,
                'label': data.get('relation_type', ''),
                'title': self._create_edge_tooltip(u, v, data),
                'color': self._get_edge_color(data),
                'width': data.get('confidence', 0.5) * 3
            }
            edges.append(edge)

        return {'nodes': nodes, 'edges': edges}

    def _export_for_plotly(self) -> Dict:
        """导出Plotly格式"""
        # 使用固定种子的spring布局，同一输入得到相同坐标
        pos = nx.spring_layout(self.graph, k=0.5, iterations=50, seed=LAYOUT['seed'])

        nodes_data = {
            'x': [],
            'y': [],
            'text': [],
            'ids': [],
            'types': []
        }

        edges_data = {
            'x': [],
            'y': [],
            'labels': []
        }

        # 节点数据
        for node_id, (x, y) in pos.items():
            node_data = self.graph.nodes[node_id]
            nodes_data['x'].append(x)
            nodes_data['y'].append(y)
            nodes_data['text'].append(node_data.get('name', node_id))
            nodes_data['ids'].append(node_id)
            nodes_data['types'].append(node_data.get('type', 'unknown'))

        # 边数据
        for u, v, data in self.graph.edges(data=True):
            x0, y0 = pos[u]
            x1, y1 = pos[v]
            edges_data['x'].extend([x0, x1, None])
            edges_data['y'].extend([y0, y1, None])
            edges_data['labels'].append(data.get('relation_type', ''))

        return {'nodes': nodes_data, 'edges': edges_data}

    def _create_node_tooltip(self, node_id: str, data: Dict) -> str:
        """创建节点提示信息"""
        lines = [
            f"<b>{data.get('name', node_id)}</b>",
            f"类型: {data.get('type', 'unknown')}",
            f"ID: {node_id}"
        ]

        if 'pagerank' in data:
            lines.append(f"PageRank: {data['pagerank']:.4f}")

        return "<br>".join(lines)

    def _create_edge_tooltip(self, u: str, v: str, data: Dict) -> str:
        """创建边提示信息"""
        lines = [
            f"<b>{data.get('relation_type', '未知关系')}</b>",
            f"置信度: {data.get('confidence', 0):.2f}",
            f"状态: {data.get('status', 'unknown')}"
        ]

        if 'evidence_text' in data and data['evidence_text']:
            evidence = data['evidence_text'][:100]
            lines.append(f"证据: {evidence}...")

        return "<br>".join(lines)

    def _get_edge_color(self, data: Dict) -> str:
        """获取边颜色（根据状态）"""
        status = data.get('status', 'candidate')
        colors = {
            'candidate': '#FFA500',  # 橙色 - 候选
            'confirmed': '#00FF00',  # 绿色 - 已确认
            'rejected': '#FF0000'    # 红色 - 已拒绝
        }
        return colors.get(status, '#808080')


GRAPH_BUILDER_VERSION = 'multi-relation-graph-v1'
# Fixed layout parameters; coordinates are stored with the snapshot.
LAYOUT = {'algorithm': 'networkx.spring_layout', 'seed': 20261022, 'iterations': 200}
ACCEPTED_STATUSES = frozenset({'human_approved', 'auto_accepted'})
SHOWN_STATUSES = ACCEPTED_STATUSES | {'candidate'}
EXCLUDED_STATUSES = frozenset({'rejected', 'superseded'})
SYMMETRIC_TYPES = frozenset({'COMPETES_WITH', 'COOPERATES_WITH'})
STRUCTURE_NOTE = '结构线索：中心性和社区只描述当前筛选图的连接结构，不代表市场份额、规模或投资价值。'


def _round(value):
    return round(float(value), 6)


def sentence_locator(chunk, text):
    """Map an evidence sentence back to the chunk parts (pages, blocks) that hold it."""
    parts = chunk['locator']['parts']
    start = chunk['text'].find(text) if text else -1
    if start < 0:
        hit, precision = parts, 'chunk'
    else:
        end, cursor, hit = start + len(text), 0, []
        # Chunk text is the parts joined by one newline, in order.
        for part in parts:
            length = part['char_end'] - part['char_start']
            if cursor < end and start < cursor + length:
                hit.append(part)
            cursor += length + 1
        precision = 'sentence'
    pages = sorted({p['physical_page'] for p in hit if p.get('physical_page') is not None})
    return {
        'locator_type': chunk['locator']['type'], 'locator_precision': precision, 'physical_pages': pages,
        'parts': [{k: v for k, v in p.items() if k not in {'char_start', 'char_end'}} for p in hit],
    }


def compute_layout(node_ids, edge_pairs):
    """Seeded layout over a sorted simple projection; identical input, identical coordinates."""
    projection = nx.Graph()
    projection.add_nodes_from(sorted(node_ids))
    projection.add_edges_from(sorted({tuple(sorted(pair)) for pair in edge_pairs}))
    if projection.number_of_nodes() == 0:
        return {}
    positions = nx.spring_layout(projection, seed=LAYOUT['seed'], iterations=LAYOUT['iterations'])
    return {node: [_round(x), _round(y)] for node, (x, y) in sorted(positions.items())}


def graph_metrics(edges, node_ids, *, label, filter_description):
    """Centrality on a recorded projection: undirected, parallel relations collapsed.

    node_ids (the research companies) are always in the projection, so an
    isolated company is reported with zero degree rather than omitted.
    """
    projection = nx.Graph()
    projection.add_nodes_from(sorted(node_ids))
    for edge in sorted(edges, key=lambda e: e['relation_id']):
        projection.add_edge(*sorted((edge['subject_id'], edge['object_id'])))
    result = {
        'label': label, 'filter': filter_description,
        'projection': 'undirected simple graph; direction ignored; parallel relations between one node pair collapsed to one link',
        'nodes': projection.number_of_nodes(), 'links': projection.number_of_edges(), 'note': STRUCTURE_NOTE,
    }
    if projection.number_of_edges() == 0:
        return {**result, 'status': 'insufficient', 'values': {}, 'communities': []}
    degree = nx.degree_centrality(projection)
    betweenness = nx.betweenness_centrality(projection, normalized=True)
    pagerank = nx.pagerank(projection)
    communities = nx.community.louvain_communities(projection, seed=LAYOUT['seed'])
    groups = sorted((sorted(group) for group in communities if len(group) > 1), key=lambda g: (-len(g), g[0]))
    values = {node: {'degree': _round(degree[node]), 'betweenness': _round(betweenness[node]), 'pagerank': _round(pagerank[node])} for node in sorted(projection)}
    return {**result, 'status': 'computed', 'values': values, 'communities': groups,
            'algorithms': {'degree': 'degree_centrality', 'betweenness': 'betweenness_centrality(normalized)', 'pagerank': 'pagerank(alpha=0.85)', 'communities': f"louvain_communities(seed={LAYOUT['seed']})"}}


def build_graph_artifact(entities, relations, evidence_rows, chunks_by_id, *, research_company_ids, research_cutoff):
    """Multi-relation graph keyed by relation_id. Rejected/superseded stay out of the graph."""
    from industry_core.date_policy import require_available
    from industry_core.errors import IntegrityError
    from industry_core.schemas import Relation
    from .graph_queries import edge_matches
    entity_index = {row['entity_id']: row for row in entities}
    missing = set(research_company_ids) - set(entity_index)
    if missing:
        raise IntegrityError(f'Research companies lack standard entities: {sorted(missing)}')
    texts = {row['evidence_id']: row for row in evidence_rows if 'text' in row}
    edges, excluded = [], {status: [] for status in sorted(EXCLUDED_STATUSES)}
    for raw in sorted(relations, key=lambda r: r['relation_id']):
        relation = raw if isinstance(raw, Relation) else Relation.from_dict(raw)
        require_available(relation.available_at, research_cutoff)
        for endpoint in (relation.subject_id, relation.object_id):
            if endpoint not in entity_index:
                raise IntegrityError('A relation references an entity outside the standard entity table')
        if relation.review_status in EXCLUDED_STATUSES:
            excluded[relation.review_status].append(relation.relation_id)
            continue
        evidence = []
        for evidence_id in relation.evidence_ids:
            row = texts.get(evidence_id)
            if row is None or row.get('chunk_id') not in chunks_by_id:
                raise IntegrityError('A graph relation cites evidence without a stored source location')
            evidence.append({
                'evidence_id': evidence_id, 'document_id': row['document_id'], 'document_version': row['document_version'],
                'chunk_id': row['chunk_id'], 'sentence_id': row['sentence_id'], 'text': row['text'],
                'rule_id': row.get('rule_id'), 'locator': sentence_locator(chunks_by_id[row['chunk_id']], row['text']),
            })
        edges.append({
            'relation_id': relation.relation_id, 'subject_id': relation.subject_id, 'object_id': relation.object_id,
            'relation_type': relation.relation_type, 'symmetric': relation.relation_type in SYMMETRIC_TYPES,
            'review_status': relation.review_status, 'inference_kind': relation.inference_kind,
            'modality': relation.modality, 'available_at': relation.available_at,
            'valid_from': relation.valid_from, 'valid_to': relation.valid_to,
            'confidence': relation.confidence, 'confidence_components': dict(relation.confidence_components),
            'rule_ids': list(relation.rule_ids), 'input_relation_ids': list(relation.input_relation_ids),
            'review_record_ids': list(relation.review_record_ids), 'evidence': evidence,
        })
    node_ids = set(research_company_ids) | {e['subject_id'] for e in edges} | {e['object_id'] for e in edges}
    layout = compute_layout(node_ids, [(e['subject_id'], e['object_id']) for e in edges])
    nodes = []
    for node_id in sorted(node_ids):
        entity = entity_index[node_id]
        touching = [e for e in edges if node_id in (e['subject_id'], e['object_id'])]
        accepted = [e for e in touching if e['review_status'] in ACCEPTED_STATUSES]
        state = 'has_accepted_relations' if accepted else ('candidates_only' if touching else 'no_relations')
        nodes.append({
            'entity_id': node_id, 'name': entity['name'], 'entity_type': entity['entity_type'],
            'aliases': list(entity.get('aliases', ())), 'codes': dict(entity.get('codes', {})),
            'is_research_company': node_id in research_company_ids, 'relation_state': state,
            'relation_counts': {status: sum(e['review_status'] == status for e in touching) for status in sorted(SHOWN_STATUSES)},
            'position': layout[node_id],
        })
    accepted_filter = {'review_statuses': sorted(ACCEPTED_STATUSES), 'include_inferred': False}
    clue_filter = {'review_statuses': sorted(SHOWN_STATUSES), 'include_inferred': True}
    centrality = {
        'accepted': graph_metrics([e for e in edges if edge_matches(e, review_statuses=ACCEPTED_STATUSES, include_inferred=False)], research_company_ids, label='已审核关系图', filter_description=accepted_filter),
        'all_shown': graph_metrics([e for e in edges if edge_matches(e, review_statuses=SHOWN_STATUSES, include_inferred=True)], research_company_ids, label='含候选与推断（待核查线索）', filter_description=clue_filter),
    }
    return {
        'graph_version': GRAPH_BUILDER_VERSION, 'research_cutoff': research_cutoff,
        'research_company_ids': list(research_company_ids), 'layout': dict(LAYOUT),
        'nodes': nodes, 'edges': edges, 'excluded': excluded, 'centrality': centrality,
    }


if __name__ == "__main__":
    # 测试图谱构建器
    from knowledge.entity_dictionary import EntityDictionary

    # 创建测试数据
    test_relations = pd.DataFrame([
        {
            'subject_id': 'CATL',
            'subject_name': '宁德时代',
            'subject_type': 'company',
            'object_id': 'battery_lfp',
            'object_name': '磷酸铁锂电池',
            'object_type': 'product',
            'relation_type': 'produces',
            'confidence': 0.95,
            'evidence_text': '宁德时代生产磷酸铁锂电池',
            'status': 'candidate'
        }
    ])

    # 构建图谱
    builder = KnowledgeGraphBuilder()
    dictionary = EntityDictionary()
    dictionary.create_product_dictionary()

    graph = builder.build_graph_from_relations(test_relations, dictionary)

    # 计算中心性
    centrality = builder.calculate_centrality()

    # 统计
    stats = builder.get_graph_statistics()
    print(f"\n图谱统计: {stats}")

    # 保存快照
    builder.save_snapshot("test_graph")
