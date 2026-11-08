"""
关系模式定义
定义规则关系模式和关系类型
"""
from typing import Dict, List, Optional
import re


class RelationPatterns:
    """关系模式管理器"""

    def __init__(self):
        """初始化关系模式"""
        # 定义关系类型
        self.relation_types = {
            'supplier': {
                'name': '供应商关系',
                'description': '公司A是公司B的供应商',
                'direction': 'directed'
            },
            'customer': {
                'name': '客户关系',
                'description': '公司A是公司B的客户',
                'direction': 'directed'
            },
            'competitor': {
                'name': '竞争关系',
                'description': '公司A与公司B存在竞争',
                'direction': 'undirected'
            },
            'partner': {
                'name': '合作关系',
                'description': '公司A与公司B合作',
                'direction': 'undirected'
            },
            'produces': {
                'name': '生产关系',
                'description': '公司生产产品',
                'direction': 'directed'
            },
            'invests': {
                'name': '投资关系',
                'description': '公司A投资公司B',
                'direction': 'directed'
            },
            'affected_by': {
                'name': '政策影响',
                'description': '公司/产品受政策影响',
                'direction': 'directed'
            }
        }

        # 定义规则模式
        self.patterns = self._create_patterns()

    def _create_patterns(self) -> Dict[str, List[Dict]]:
        """
        创建关系抽取的规则模式

        Returns:
            关系模式字典
        """
        patterns = {
            'supplier': [
                {
                    'pattern': r'(.+?)(供应|提供|出售|销售)(.+?)给(.+)',
                    'subject_group': 1,
                    'object_group': 4,
                    'confidence': 0.9
                },
                {
                    'pattern': r'(.+?)向(.+?)(采购|购买|订购)(.+)',
                    'subject_group': 1,
                    'object_group': 2,
                    'relation': 'customer',  # 反向关系
                    'confidence': 0.9
                },
                {
                    'pattern': r'(.+?)是(.+?)的(主要)?供应商',
                    'subject_group': 1,
                    'object_group': 2,
                    'confidence': 0.95
                }
            ],
            'customer': [
                {
                    'pattern': r'(.+?)的(主要)?客户(包括|有|为)(.+)',
                    'subject_group': 1,
                    'object_group': 4,
                    'confidence': 0.9
                },
                {
                    'pattern': r'(.+?)(获得|拿到|签署)(.+?)订单',
                    'subject_group': 1,
                    'object_group': 3,
                    'confidence': 0.85
                }
            ],
            'competitor': [
                {
                    'pattern': r'(.+?)与(.+?)(竞争|对手|竞品)',
                    'subject_group': 1,
                    'object_group': 2,
                    'confidence': 0.9
                },
                {
                    'pattern': r'(.+?)和(.+?)在(.+?)(市场|领域)(展开竞争|形成竞争)',
                    'subject_group': 1,
                    'object_group': 2,
                    'confidence': 0.85
                },
                {
                    'pattern': r'(.+?)、(.+?)等(主要)?竞争对手',
                    'subject_group': 1,
                    'object_group': 2,
                    'confidence': 0.8
                }
            ],
            'partner': [
                {
                    'pattern': r'(.+?)与(.+?)(合作|联合|协同|共同)',
                    'subject_group': 1,
                    'object_group': 2,
                    'confidence': 0.9
                },
                {
                    'pattern': r'(.+?)和(.+?)签署(战略)?合作协议',
                    'subject_group': 1,
                    'object_group': 2,
                    'confidence': 0.95
                }
            ],
            'produces': [
                {
                    'pattern': r'(.+?)(生产|制造|研发|推出)(.+?)(电池|产品)',
                    'subject_group': 1,
                    'object_group': 3,
                    'confidence': 0.9
                },
                {
                    'pattern': r'(.+?)的(主要)?产品(包括|有|为)(.+)',
                    'subject_group': 1,
                    'object_group': 4,
                    'confidence': 0.85
                }
            ],
            'invests': [
                {
                    'pattern': r'(.+?)(投资|入股|参股)(.+)',
                    'subject_group': 1,
                    'object_group': 3,
                    'confidence': 0.9
                },
                {
                    'pattern': r'(.+?)成为(.+?)的股东',
                    'subject_group': 1,
                    'object_group': 2,
                    'confidence': 0.95
                }
            ],
            'affected_by': [
                {
                    'pattern': r'(.+?)(受|根据|按照|遵守)(.+?)(政策|规定|标准|要求)',
                    'subject_group': 1,
                    'object_group': 3,
                    'confidence': 0.85
                },
                {
                    'pattern': r'(.+?)(支持|鼓励|促进)(.+?)(发展|应用)',
                    'subject_group': 3,
                    'object_group': 1,
                    'relation': 'supported_by',
                    'confidence': 0.8
                }
            ]
        }

        return patterns

    def match_pattern(self, text: str, relation_type: str = None) -> List[Dict]:
        """
        匹配文本中的关系模式

        Args:
            text: 文本
            relation_type: 指定关系类型，None表示匹配所有类型

        Returns:
            匹配结果列表
        """
        matches = []

        # 确定要匹配的关系类型
        if relation_type:
            types_to_match = [relation_type] if relation_type in self.patterns else []
        else:
            types_to_match = self.patterns.keys()

        # 对每种关系类型尝试匹配
        for rel_type in types_to_match:
            for pattern_def in self.patterns[rel_type]:
                pattern = pattern_def['pattern']
                match = re.search(pattern, text)

                if match:
                    subject = match.group(pattern_def['subject_group']).strip()
                    object_ = match.group(pattern_def['object_group']).strip()

                    # 获取实际关系类型（可能被重定向）
                    actual_relation = pattern_def.get('relation', rel_type)

                    matches.append({
                        'relation_type': actual_relation,
                        'subject': subject,
                        'object': object_,
                        'confidence': pattern_def['confidence'],
                        'matched_text': match.group(0),
                        'pattern': pattern
                    })

        return matches

    def extract_relations_from_chunk(
        self,
        chunk: Dict,
        entity_dictionary
    ) -> List[Dict]:
        """
        从文档片段中提取关系

        Args:
            chunk: 文档片段
            entity_dictionary: 实体词典

        Returns:
            关系列表
        """
        text = chunk.get('text', '')
        relations = []

        # 1. 使用规则模式匹配
        pattern_matches = self.match_pattern(text)

        for match in pattern_matches:
            # 标准化实体
            subject = entity_dictionary.standardize_entity(match['subject'])
            object_ = entity_dictionary.standardize_entity(match['object'])

            relation = {
                'relation_type': match['relation_type'],
                'subject_id': subject['id'],
                'subject_name': subject['name'],
                'subject_type': subject['type'],
                'object_id': object_['id'],
                'object_name': object_['name'],
                'object_type': object_['type'],
                'confidence': match['confidence'],
                'evidence_text': match['matched_text'],
                'evidence_chunk_id': chunk.get('chunk_id'),
                'evidence_document_id': chunk.get('document_id'),
                'evidence_page': chunk.get('page'),
                'extraction_method': 'rule_pattern',
                'status': 'candidate'
            }

            relations.append(relation)

        return relations

    def get_relation_schema(self) -> Dict:
        """
        获取关系JSON Schema

        Returns:
            JSON Schema定义
        """
        schema = {
            "type": "object",
            "properties": {
                "relation_type": {
                    "type": "string",
                    "enum": list(self.relation_types.keys())
                },
                "subject_id": {"type": "string"},
                "subject_name": {"type": "string"},
                "subject_type": {"type": "string"},
                "object_id": {"type": "string"},
                "object_name": {"type": "string"},
                "object_type": {"type": "string"},
                "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                "evidence_text": {"type": "string"},
                "evidence_chunk_id": {"type": "string"},
                "evidence_document_id": {"type": "string"},
                "evidence_page": {"type": "integer"},
                "extraction_method": {"type": "string"},
                "status": {
                    "type": "string",
                    "enum": ["candidate", "confirmed", "rejected"]
                }
            },
            "required": [
                "relation_type", "subject_id", "subject_name",
                "object_id", "object_name", "evidence_text"
            ]
        }

        return schema


RULESET_VERSION = 'battery-relation-rules-v1'

# Modality cues. A negated sentence yields no relation; planned and conditional
# statements are kept as such and can never be auto-accepted.
NEGATION_CUES = ('未与', '没有与', '尚未', '并未', '未能', '未获得', '未签署', '终止', '解除', '不再', '取消')
PLAN_CUES = ('拟', '计划', '将于', '预计将', '有望', '将在', '筹划', '筹建', '在建', '建设中', '开工建设', '的建设', '封顶', '规划', '力争', '潜在', '未来将', '将推动')
# A product list stops at these words: "布局/储备" a technology is not producing it.
PRODUCT_LIST_STOPS = ('布局', '储备', '前沿', '探索', '研究', '预研')
CONDITION_CUES = ('如果', '假如', '倘若', '一旦', '如未能', '如本公司', '若公司', '若客户', '若未能', '若出现', '若发生')

# Rule templates over a sentence where standard mentions are replaced by
# placeholders. {S} is the subject role, {O} the object role, {L} a run of
# object mentions joined by list separators. Every rule names its direction.
# Placeholder syntax keeps the whole pattern auditable as one string.
_TEMPLATE_RULES = (
    # Optional {S}: without an explicit subject the issuer is the subject and the
    # relation is recorded as contextual, not direct.
    {'rule_id': 'serves_customer_list', 'relation_type': 'SERVES', 'pattern': r'(?:{S}[^。；]{0,40}?)?与{L}\s*等?(?:国内外|海外|国内)?(?:客户)[^。；]{0,10}?合作', 'object_role': 'customer', 'confidence': 0.85},
    {'rule_id': 'cooperates_list', 'relation_type': 'COOPERATES_WITH', 'pattern': r'(?:{S}[^。；]{0,40}?)?与{L}[^。；]{0,10}?(?:深化|强化|深入|开展|保持|建立)?[^。；]{0,6}?合作', 'object_role': 'partner', 'confidence': 0.8},
    {'rule_id': 'cooperates_counterparty_first', 'relation_type': 'COOPERATES_WITH', 'pattern': r'{O}[^。；]{0,10}?与{S}[^。；]{0,20}?合作', 'object_role': 'partner', 'confidence': 0.75},
    {'rule_id': 'serves_named_customers', 'relation_type': 'SERVES', 'pattern': r'{S}[^。；]{0,60}?(?:助力|配套|服务|供货|交付)[^。；]{0,4}?{L}等?[^。；]{0,10}?(?:客户|车型|车企)', 'object_role': 'customer', 'confidence': 0.8},
    {'rule_id': 'serves_customer_list_subject', 'relation_type': 'SERVES', 'pattern': r'{L}等(?:一批)?(?:新的?)?(?:国际)?(?:战略)?客户', 'object_role': 'customer', 'issuer_subject': True, 'confidence': 0.75},
    {'rule_id': 'serves_nomination', 'relation_type': 'SERVES', 'pattern': r'{S}[^。；]{0,40}?(?:获得|收到|取得)[^。；]{0,6}?{L}[^。；]{0,20}?定点', 'object_role': 'customer', 'confidence': 0.9},
    {'rule_id': 'serves_supply_agreement', 'relation_type': 'SERVES', 'pattern': r'{S}[^。；]{0,30}?与{O}[^。；]{0,10}?(?:签订|签署)[^。；]{0,20}?(?:供货协议|采购协议|主采购协议|供应协议|采购定点)', 'object_role': 'customer', 'confidence': 0.9},
    {'rule_id': 'serves_supplies_to', 'relation_type': 'SERVES', 'pattern': r'{S}[^。；]{0,30}?向{O}[^。；]{0,10}?(?:供应|提供|生产和交付|交付)', 'object_role': 'customer', 'confidence': 0.85},
    {'rule_id': 'serves_cooperative_mass_production', 'relation_type': 'SERVES', 'pattern': r'{P}[^。；]{0,4}?与{O}合作实现量产', 'object_role': 'customer', 'issuer_subject': True, 'confidence': 0.8},
    {'rule_id': 'cooperates_strategic', 'relation_type': 'COOPERATES_WITH', 'pattern': r'{S}[^。；]{0,30}?与{L}[^。；]{0,30}?(?:建立|签署|签订|达成)[^。；]{0,10}?(?:长期)?战略合作', 'object_role': 'partner', 'confidence': 0.85},
    {'rule_id': 'invests_strategic_investor', 'relation_type': 'INVESTS_IN', 'pattern': r'(?:向|为)(?:战略投资者|特定投资者)[^。；]{0,6}?{O}[^。；]{0,10}?(?:定向增发|发行)', 'object_role': 'investor', 'reverse': True, 'issuer_subject': True, 'confidence': 0.9},
    {'rule_id': 'produces_main_products', 'relation_type': 'PRODUCES', 'pattern': r'{S}[^。]{0,30}?(?:主要产品|主要从事|可提供|主要业务是|主要产品为|主要产品包括)[^。]{0,120}?{P}', 'object_role': 'product', 'all_products': True, 'confidence': 0.85},
    {'rule_id': 'produces_launch', 'relation_type': 'PRODUCES', 'pattern': r'{S}[^。；]{0,40}?(?:发布|推出|量产|生产|开发)[^。；]{0,30}?{P}', 'object_role': 'product', 'all_products': True, 'confidence': 0.8},
    {'rule_id': 'produces_product_heading', 'relation_type': 'PRODUCES', 'pattern': r'(?:动力电池|储能电池|圆柱电池)主要产品[：:][^。]{0,120}?{P}', 'object_role': 'product', 'all_products': True, 'issuer_subject': True, 'confidence': 0.85},
    {'rule_id': 'located_overseas_plant', 'relation_type': 'LOCATED_IN', 'pattern': r'{S}[^。；]{0,40}?(?:在|于){R}[^。；]{0,20}?(?:工厂|基地|生产基地|项目|产能)', 'object_role': 'region', 'confidence': 0.75},
    {'rule_id': 'located_country_plant', 'relation_type': 'LOCATED_IN', 'pattern': r'{R}(?:工厂|生产基地|基地)', 'object_role': 'region', 'issuer_subject': True, 'confidence': 0.7},
)

# Market-share statements only produce a COMPETES_WITH *signal*, never a
# direct relation: sharing a market is not the same as a stated rivalry.
SHARE_SIGNAL = r'(?:市占率|市场份额|市场占有率|装机量|装车量|出货量|使用量)[^。；]{0,30}?(?:第[一二三四五六七八九十\d]+|前[三五十]|全球第|国内第|TOP\s*\d+)'


def compile_rules():
    import re
    compiled = []
    for rule in _TEMPLATE_RULES:
        pattern = rule['pattern']
        # S marks the document issuer (by alias or self-reference).
        pattern = pattern.replace('{S}', '(?P<S>\x01S\\d+\x02)')
        pattern = pattern.replace('{O}', '(?P<O>\x01[CO]\\d+\x02)')
        pattern = pattern.replace('{L}', '(?P<L>\x01[CO]\\d+\x02(?:[、，,和及与 ]{1,3}\x01[CO]\\d+\x02)*)')
        pattern = pattern.replace('{P}', '(?P<P>\x01P\\d+\x02)')
        pattern = pattern.replace('{R}', '(?P<R>\x01R\\d+\x02)')
        compiled.append({**rule, 'regex': re.compile(pattern)})
    return tuple(compiled)


RISK_HEADING = r'^\s*(?:[（(]?[0-9一二三四五六七八九十]{1,2}[)）、.．]\s*)?(?:•\s*)?(?P<name>[^，。；：:]{2,24}?)(?:风险|风险因素)\s*$'
RISK_SECTION_START = r'(?:可能面[对临]的风险|风险与不确定因素|风险因素|面临的风险)'


if __name__ == "__main__":
    # 测试关系模式
    patterns = RelationPatterns()

    # 测试文本
    test_texts = [
        "宁德时代是特斯拉的主要供应商",
        "比亚迪与广汽集团签署战略合作协议",
        "宁德时代和比亚迪在动力电池市场展开竞争",
        "亿纬锂能生产磷酸铁锂电池",
        "新能源汽车产业发展规划支持动力电池发展"
    ]

    print("关系模式测试:\n")
    for text in test_texts:
        matches = patterns.match_pattern(text)
        print(f"文本: {text}")
        if matches:
            for match in matches:
                print(f"  关系: {match['subject']} --[{match['relation_type']}]--> {match['object']}")
                print(f"  置信度: {match['confidence']}")
        else:
            print("  未匹配到关系")
        print()
