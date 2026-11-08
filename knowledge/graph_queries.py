"""
知识图谱查询
提供图谱查询接口
"""
import networkx as nx
from typing import Dict, List, Optional, Set, Tuple


class GraphQueries:
    """图谱查询器"""

    def __init__(self, graph: nx.DiGraph):
        """
        初始化查询器

        Args:
            graph: NetworkX图
        """
        self.graph = graph

    def get_node_relations(
        self,
        node_id: str,
        relation_types: List[str] = None,
        direction: str = 'both'
    ) -> List[Dict]:
        """
        获取节点的所有关系

        Args:
            node_id: 节点ID
            relation_types: 关系类型过滤
            direction: 方向 (in/out/both)

        Returns:
            关系列表
        """
        if node_id not in self.graph:
            return []

        relations = []

        # 出边（该节点作为主体）
        if direction in ['out', 'both']:
            for _, target, data in self.graph.out_edges(node_id, data=True):
                if relation_types and data.get('relation_type') not in relation_types:
                    continue

                relations.append({
                    'direction': 'out',
                    'source': node_id,
                    'target': target,
                    'target_name': self.graph.nodes[target].get('name', target),
                    'relation_type': data.get('relation_type'),
                    'confidence': data.get('confidence', 0),
                    'evidence': data.get('evidence_text', ''),
                    'status': data.get('status', 'candidate')
                })

        # 入边（该节点作为客体）
        if direction in ['in', 'both']:
            for source, _, data in self.graph.in_edges(node_id, data=True):
                if relation_types and data.get('relation_type') not in relation_types:
                    continue

                relations.append({
                    'direction': 'in',
                    'source': source,
                    'source_name': self.graph.nodes[source].get('name', source),
                    'target': node_id,
                    'relation_type': data.get('relation_type'),
                    'confidence': data.get('confidence', 0),
                    'evidence': data.get('evidence_text', ''),
                    'status': data.get('status', 'candidate')
                })

        return relations

    def get_suppliers(self, company_id: str) -> List[Dict]:
        """
        获取公司的供应商

        Args:
            company_id: 公司ID

        Returns:
            供应商列表
        """
        suppliers = []

        for source, _, data in self.graph.in_edges(company_id, data=True):
            if data.get('relation_type') == 'supplier':
                suppliers.append({
                    'id': source,
                    'name': self.graph.nodes[source].get('name', source),
                    'confidence': data.get('confidence', 0),
                    'evidence': data.get('evidence_text', '')
                })

        return suppliers

    def get_customers(self, company_id: str) -> List[Dict]:
        """
        获取公司的客户

        Args:
            company_id: 公司ID

        Returns:
            客户列表
        """
        customers = []

        for _, target, data in self.graph.out_edges(company_id, data=True):
            if data.get('relation_type') == 'customer':
                customers.append({
                    'id': target,
                    'name': self.graph.nodes[target].get('name', target),
                    'confidence': data.get('confidence', 0),
                    'evidence': data.get('evidence_text', '')
                })

        return customers

    def get_competitors(self, company_id: str) -> List[Dict]:
        """
        获取公司的竞争对手

        Args:
            company_id: 公司ID

        Returns:
            竞争对手列表
        """
        competitors = []

        # 检查出边和入边（竞争关系是对称的）
        for _, target, data in self.graph.out_edges(company_id, data=True):
            if data.get('relation_type') == 'competitor':
                competitors.append({
                    'id': target,
                    'name': self.graph.nodes[target].get('name', target),
                    'confidence': data.get('confidence', 0),
                    'evidence': data.get('evidence_text', '')
                })

        for source, _, data in self.graph.in_edges(company_id, data=True):
            if data.get('relation_type') == 'competitor':
                # 避免重复
                if source not in [c['id'] for c in competitors]:
                    competitors.append({
                        'id': source,
                        'name': self.graph.nodes[source].get('name', source),
                        'confidence': data.get('confidence', 0),
                        'evidence': data.get('evidence_text', '')
                    })

        return competitors

    def get_partners(self, company_id: str) -> List[Dict]:
        """
        获取公司的合作伙伴

        Args:
            company_id: 公司ID

        Returns:
            合作伙伴列表
        """
        partners = []

        # 检查出边和入边
        for _, target, data in self.graph.out_edges(company_id, data=True):
            if data.get('relation_type') == 'partner':
                partners.append({
                    'id': target,
                    'name': self.graph.nodes[target].get('name', target),
                    'confidence': data.get('confidence', 0),
                    'evidence': data.get('evidence_text', '')
                })

        for source, _, data in self.graph.in_edges(company_id, data=True):
            if data.get('relation_type') == 'partner':
                if source not in [p['id'] for p in partners]:
                    partners.append({
                        'id': source,
                        'name': self.graph.nodes[source].get('name', source),
                        'confidence': data.get('confidence', 0),
                        'evidence': data.get('evidence_text', '')
                    })

        return partners

    def get_products(self, company_id: str) -> List[Dict]:
        """
        获取公司生产的产品

        Args:
            company_id: 公司ID

        Returns:
            产品列表
        """
        products = []

        for _, target, data in self.graph.out_edges(company_id, data=True):
            if data.get('relation_type') == 'produces':
                target_type = self.graph.nodes[target].get('type')
                if target_type == 'product':
                    products.append({
                        'id': target,
                        'name': self.graph.nodes[target].get('name', target),
                        'confidence': data.get('confidence', 0),
                        'evidence': data.get('evidence_text', '')
                    })

        return products

    def get_industry_chain(
        self,
        start_node: str = None,
        max_depth: int = 3
    ) -> Dict:
        """
        获取产业链（上下游关系）

        Args:
            start_node: 起始节点
            max_depth: 最大深度

        Returns:
            产业链数据
        """
        # Dashboard 的全行业视图不传起点时，返回完整图谱和分层结果。
        if start_node is None:
            nodes = []
            for node, data in self.graph.nodes(data=True):
                node_type = data.get('type', 'unknown')
                if node_type in {'raw_material', 'supplier', 'policy'}:
                    layer = 'upstream'
                elif node_type in {'product', 'company', 'technology', 'unknown'}:
                    layer = 'midstream'
                else:
                    layer = 'downstream'
                nodes.append({
                    'id': node,
                    'name': data.get('name', node),
                    'type': node_type,
                    'depth': 1,
                    'layer': layer
                })
            edges = [
                {
                    'source': source,
                    'target': target,
                    'relation_type': data.get('relation_type'),
                    'confidence': data.get('confidence', 0)
                }
                for source, target, data in self.graph.edges(data=True)
            ]
            return {
                'nodes': nodes,
                'edges': edges,
                'upstream': [n for n in nodes if n['layer'] == 'upstream'],
                'midstream': [n for n in nodes if n['layer'] == 'midstream'],
                'downstream': [n for n in nodes if n['layer'] == 'downstream']
            }

        if start_node not in self.graph:
            return {
                'nodes': [], 'edges': [], 'upstream': [],
                'midstream': [], 'downstream': []
            }

        # 使用BFS遍历
        visited = {start_node}
        queue = [(start_node, 0)]
        nodes = []
        edges = []

        while queue:
            node, depth = queue.pop(0)

            if depth >= max_depth:
                continue

            node_data = self.graph.nodes[node]
            nodes.append({
                'id': node,
                'name': node_data.get('name', node),
                'type': node_data.get('type', 'unknown'),
                'depth': depth
            })

            # 遍历相关关系（供应商、客户、生产）
            for neighbor in self.graph.neighbors(node):
                edge_data = self.graph[node][neighbor]
                relation_type = edge_data.get('relation_type')

                # 只包含产业链相关关系
                if relation_type in ['supplier', 'customer', 'produces']:
                    edges.append({
                        'source': node,
                        'target': neighbor,
                        'relation_type': relation_type,
                        'confidence': edge_data.get('confidence', 0)
                    })

                    if neighbor not in visited:
                        visited.add(neighbor)
                        queue.append((neighbor, depth + 1))

        return {'nodes': nodes, 'edges': edges}

    def get_shortest_path(
        self,
        source: str,
        target: str
    ) -> Optional[List[str]]:
        """
        获取两个节点间的最短路径

        Args:
            source: 起始节点
            target: 目标节点

        Returns:
            路径列表（节点ID）
        """
        if source not in self.graph or target not in self.graph:
            return None

        try:
            path = nx.shortest_path(self.graph, source, target)
            return path
        except nx.NetworkXNoPath:
            return None

    def get_node_neighbors(
        self,
        node_id: str,
        hop: int = 1
    ) -> Set[str]:
        """
        获取节点的N跳邻居

        Args:
            node_id: 节点ID
            hop: 跳数

        Returns:
            邻居节点ID集合
        """
        if node_id not in self.graph:
            return set()

        neighbors = {node_id}
        current_level = {node_id}

        for _ in range(hop):
            next_level = set()
            for node in current_level:
                next_level.update(self.graph.neighbors(node))
                next_level.update(self.graph.predecessors(node))
            neighbors.update(next_level)
            current_level = next_level

        neighbors.remove(node_id)  # 移除起始节点本身
        return neighbors

    def get_subgraph_around_node(
        self,
        node_id: str,
        hop: int = 1
    ) -> nx.DiGraph:
        """
        获取节点周围的子图

        Args:
            node_id: 节点ID
            hop: 跳数

        Returns:
            子图
        """
        neighbors = self.get_node_neighbors(node_id, hop)
        neighbors.add(node_id)

        return self.graph.subgraph(neighbors).copy()

    def search_nodes(
        self,
        keyword: str,
        node_type: str = None
    ) -> List[Dict]:
        """
        搜索节点

        Args:
            keyword: 关键词
            node_type: 节点类型过滤

        Returns:
            匹配的节点列表
        """
        results = []

        for node_id, data in self.graph.nodes(data=True):
            # 类型过滤
            if node_type and data.get('type') != node_type:
                continue

            # 关键词匹配
            name = data.get('name', '')
            if keyword.lower() in name.lower() or keyword.lower() in node_id.lower():
                results.append({
                    'id': node_id,
                    'name': name,
                    'type': data.get('type', 'unknown')
                })

        return results

    def get_top_nodes_by_centrality(
        self,
        metric: str = 'pagerank',
        top_k: int = 10
    ) -> List[Dict]:
        """
        获取中心性最高的节点

        Args:
            metric: 中心性指标 (degree/pagerank/in_degree/out_degree)
            top_k: 返回前K个

        Returns:
            节点列表
        """
        nodes_with_scores = []

        for node_id, data in self.graph.nodes(data=True):
            score = data.get(metric, 0)
            nodes_with_scores.append({
                'id': node_id,
                'name': data.get('name', node_id),
                'type': data.get('type', 'unknown'),
                metric: score
            })

        # 排序
        nodes_with_scores.sort(key=lambda x: x[metric], reverse=True)

        return nodes_with_scores[:top_k]


DEFAULT_STATUSES = frozenset({'human_approved', 'auto_accepted', 'candidate'})
# Supply-chain direction is fixed: subject is the supplying/serving side
# (upstream), object is the receiving side (downstream).
CHAIN_TYPES = frozenset({'SUPPLIES', 'SERVES'})


def edge_matches(edge, *, company_ids=None, relation_types=None, review_statuses=DEFAULT_STATUSES,
                 include_inferred=True, include_planned=True, available_by=None):
    """One predicate used by every query, so no view can bypass a filter."""
    from industry_core.date_policy import instant
    if review_statuses is not None and edge['review_status'] not in review_statuses:
        return False
    if relation_types is not None and edge['relation_type'] not in relation_types:
        return False
    if not include_inferred and edge['inference_kind'] == 'inferred':
        return False
    if not include_planned and edge['modality'] != 'asserted':
        return False
    if company_ids is not None and edge['subject_id'] not in company_ids and edge['object_id'] not in company_ids:
        return False
    if available_by is not None and instant(edge['available_at']) > instant(available_by):
        return False
    return True


class IndustryGraph:
    """Queries over a graph artifact. Every result carries relation_id and evidence."""

    def __init__(self, artifact):
        self.artifact = artifact
        self.nodes = {node['entity_id']: node for node in artifact['nodes']}
        self.edges = {edge['relation_id']: edge for edge in artifact['edges']}
        self.cutoff = artifact['research_cutoff']

    def _filters(self, filters):
        from industry_core.date_policy import tightened_cutoff
        filters = dict(filters or {})
        # A view may narrow the date but never look past the frozen cutoff.
        filters['available_by'] = tightened_cutoff(self.cutoff, filters.get('available_by')).isoformat()
        return filters

    def filtered_edges(self, **filters):
        filters = self._filters(filters)
        return [edge for _, edge in sorted(self.edges.items()) if edge_matches(edge, **filters)]

    def subgraph(self, **filters):
        """Edge-based view: only matching relations and the nodes they touch.

        Research companies with no matching relation stay visible and say so.
        """
        edges = self.filtered_edges(**filters)
        node_ids = {e['subject_id'] for e in edges} | {e['object_id'] for e in edges}
        keep = set(filters.get('company_ids') or self.artifact['research_company_ids'])
        node_ids |= keep & set(self.nodes)
        nodes = []
        for node_id in sorted(node_ids):
            node = dict(self.nodes[node_id])
            count = sum(node_id in (e['subject_id'], e['object_id']) for e in edges)
            node['visible_relation_count'] = count
            node['visible_state'] = 'shown' if count else '尚无符合筛选条件的关系'
            nodes.append(node)
        return {'nodes': nodes, 'edges': edges, 'filters': self._filters(filters)}

    def neighbors(self, entity_id, relation_types=None, **filters):
        if entity_id not in self.nodes:
            return []
        rows = []
        for edge in self.filtered_edges(relation_types=relation_types, **filters):
            if entity_id not in (edge['subject_id'], edge['object_id']):
                continue
            if edge['subject_id'] == entity_id:
                other, direction = edge['object_id'], 'out'
            else:
                other, direction = edge['subject_id'], 'in'
            if edge['symmetric']:
                direction = 'symmetric'
            rows.append({'entity_id': other, 'name': self.nodes[other]['name'], 'direction': direction, 'relation_id': edge['relation_id'], 'relation_type': edge['relation_type'], 'review_status': edge['review_status'], 'inference_kind': edge['inference_kind'], 'modality': edge['modality'], 'evidence_count': len(edge['evidence'])})
        return rows

    def find_paths(self, source_id, target_id, max_hops=3, **filters):
        """Simple paths as relation lists; direction is ignored for reachability."""
        if source_id not in self.nodes or target_id not in self.nodes or source_id == target_id:
            return []
        adjacency = {}
        for edge in self.filtered_edges(**filters):
            adjacency.setdefault(edge['subject_id'], []).append((edge['object_id'], edge))
            adjacency.setdefault(edge['object_id'], []).append((edge['subject_id'], edge))
        paths, stack = [], [(source_id, [], {source_id})]
        while stack:
            node, path, seen = stack.pop()
            if len(path) >= max_hops:
                continue
            for other, edge in sorted(adjacency.get(node, ()), key=lambda item: (item[0], item[1]['relation_id']), reverse=True):
                if other in seen:
                    continue
                step = path + [{'from': node, 'to': other, 'relation_id': edge['relation_id'], 'relation_type': edge['relation_type'], 'review_status': edge['review_status']}]
                if other == target_id:
                    paths.append(step)
                else:
                    stack.append((other, step, seen | {other}))
        return sorted(paths, key=lambda p: (len(p), [s['relation_id'] for s in p]))

    def industry_chain(self, **filters):
        """Upstream → company → downstream, using only supply-direction relations."""
        edges = self.filtered_edges(**filters)
        companies = filters.get('company_ids') or self.artifact['research_company_ids']
        chain = [e for e in edges if e['relation_type'] in CHAIN_TYPES]
        upstream = sorted({e['subject_id'] for e in chain if e['object_id'] in companies and e['subject_id'] not in companies})
        downstream = sorted({e['object_id'] for e in chain if e['subject_id'] in companies and e['object_id'] not in companies})
        products = sorted({e['object_id'] for e in edges if e['relation_type'] == 'PRODUCES' and e['subject_id'] in companies})
        def layer(ids, empty):
            return {'nodes': [self.nodes[i] for i in ids], 'status': 'shown' if ids else empty}
        return {
            'upstream': layer(upstream, '资料不足：当前快照没有指向研究公司的供应关系'),
            'midstream': layer(sorted(companies), 'no companies'),
            'products': layer(products, '资料不足：没有符合筛选条件的产品关系'),
            'downstream': layer(downstream, '资料不足：没有符合筛选条件的客户关系'),
            'edges': [e for e in edges if e['relation_type'] in CHAIN_TYPES | {'PRODUCES'} and (e['subject_id'] in companies or e['object_id'] in companies)],
            'direction_rule': 'SUPPLIES/SERVES: subject is upstream (supplying side), object is downstream (receiving side)',
            'filters': self._filters(filters),
        }

    def company_view(self, company_id, **filters):
        if company_id not in self.nodes:
            raise KeyError(company_id)
        relations = self.neighbors(company_id, **filters)
        return {'company': self.nodes[company_id], 'relations': relations,
                'status': 'shown' if relations else '尚无符合筛选条件的关系',
                'centrality': {name: view['values'].get(company_id) for name, view in self.artifact['centrality'].items()}}

    def shared_counterparties(self, company_ids, *, kind, **filters):
        """Direction-aware overlap over the same eligible edge set used by every graph query."""
        from industry_core.errors import InputError
        companies = tuple(dict.fromkeys(company_ids))
        if kind not in {'suppliers', 'customers'} or len(companies) < 2 or any(c not in self.nodes for c in companies):
            raise InputError('Overlap needs at least two known companies and suppliers/customers kind')
        if 'relation_types' in filters or 'company_ids' in filters:
            raise InputError('Overlap defines its own company and supply-type filters')
        edges = self.filtered_edges(relation_types=CHAIN_TYPES, **filters)
        support = {}
        for edge in edges:
            owner, other = ((edge['object_id'], edge['subject_id']) if kind == 'suppliers'
                            else (edge['subject_id'], edge['object_id']))
            if owner in companies and other not in companies:
                support.setdefault(other, {}).setdefault(owner, []).append(edge)
        common = []
        for other, by_company in sorted(support.items()):
            if not set(companies) <= set(by_company):
                continue
            common.append({'entity_id': other, 'name': self.nodes[other]['name'],
                           'support': {c: [{'relation_id': e['relation_id'], 'review_status': e['review_status'],
                                           'modality': e['modality'], 'inference_kind': e['inference_kind'],
                                           'evidence': e['evidence']} for e in by_company[c]] for c in companies},
                           'all_support_reviewed': all(e['review_status'] in {'human_approved', 'auto_accepted'}
                                                       for c in companies for e in by_company[c])})
        return {'company_ids': list(companies), 'kind': kind, 'counterparties': common,
                'status': 'shown' if common else 'insufficient', 'filters': self._filters(filters),
                'note': '共同对象是结构线索，不据此自动认定竞争或批准关系'}

    def relation_detail(self, relation_id):
        """Facts and source locations for one selected relation (graph click/list entry)."""
        edge = self.edges.get(relation_id)
        if edge is None:
            raise KeyError(relation_id)
        detail = dict(edge)
        detail['subject'] = self.nodes[edge['subject_id']]
        detail['object'] = self.nodes[edge['object_id']]
        detail['same_type_relation_count'] = sum(e['relation_type'] == edge['relation_type'] for e in self.edges.values())
        if edge['inference_kind'] == 'inferred':
            detail['inference_note'] = '程序推断：依据双方各自的原文表述，原文未直接陈述该关系'
        return detail


if __name__ == "__main__":
    # 测试图谱查询
    import networkx as nx

    # 创建测试图
    G = nx.DiGraph()
    G.add_node('CATL', name='宁德时代', type='company')
    G.add_node('BYD', name='比亚迪', type='company')
    G.add_node('battery_lfp', name='磷酸铁锂电池', type='product')

    G.add_edge('CATL', 'battery_lfp', relation_type='produces', confidence=0.95)
    G.add_edge('BYD', 'battery_lfp', relation_type='produces', confidence=0.90)
    G.add_edge('CATL', 'BYD', relation_type='competitor', confidence=0.85)

    # 查询
    queries = GraphQueries(G)

    print("宁德时代的关系:")
    relations = queries.get_node_relations('CATL')
    for rel in relations:
        print(f"  {rel}")

    print("\n宁德时代的竞争对手:")
    competitors = queries.get_competitors('CATL')
    for comp in competitors:
        print(f"  {comp}")

    print("\n宁德时代的产品:")
    products = queries.get_products('CATL')
    for prod in products:
        print(f"  {prod}")
