"""
实体词典管理
负责公司、产品、政策等实体的标准化管理
"""
from pathlib import Path
from typing import Dict, List, Optional, Set
import json
import pandas as pd


class EntityDictionary:
    """实体词典管理器"""

    def __init__(self, data_dir: str = "data/industry"):
        """
        初始化实体词典

        Args:
            data_dir: 数据目录
        """
        self.data_dir = Path(data_dir)
        self.dictionaries_dir = self.data_dir / "dictionaries"
        self.dictionaries_dir.mkdir(parents=True, exist_ok=True)

        # 加载公司字典
        self.companies = {}
        self.company_aliases = {}

        # 加载产品字典
        self.products = {}
        self.product_aliases = {}

        # 加载政策字典
        self.policies = {}

        # 初始化
        self._load_dictionaries()

    def _load_dictionaries(self):
        """加载所有词典"""
        # 加载公司
        companies_file = self.data_dir / "financials" / "companies.csv"
        if companies_file.exists():
            df = pd.read_csv(companies_file, encoding='utf-8-sig')
            for _, row in df.iterrows():
                company_id = row['company_id']
                company_name = row['company_name']

                # 存储标准信息
                self.companies[company_id] = {
                    'id': company_id,
                    'name': company_name,
                    'stock_code': row.get('stock_code', ''),
                    'type': 'company'
                }

                # 处理别名
                aliases_str = row.get('aliases', '[]')
                if pd.notna(aliases_str):
                    try:
                        aliases = json.loads(aliases_str)
                        for alias in aliases:
                            self.company_aliases[alias.lower()] = company_id
                    except:
                        pass

                # 主名称也作为别名
                self.company_aliases[company_name.lower()] = company_id

    def create_product_dictionary(self) -> Dict:
        """
        创建产品词典

        Returns:
            产品词典
        """
        # 动力电池行业主要产品
        products = {
            'battery_lfp': {
                'id': 'battery_lfp',
                'name': '磷酸铁锂电池',
                'aliases': ['磷酸铁锂', 'LFP', 'LiFePO4', '铁锂电池'],
                'category': '动力电池',
                'type': 'product'
            },
            'battery_ncm': {
                'id': 'battery_ncm',
                'name': '三元锂电池',
                'aliases': ['三元电池', 'NCM', 'NCA', '镍钴锰', '镍钴铝'],
                'category': '动力电池',
                'type': 'product'
            },
            'battery_sodium': {
                'id': 'battery_sodium',
                'name': '钠离子电池',
                'aliases': ['钠电池', '钠离子'],
                'category': '动力电池',
                'type': 'product'
            },
            'battery_solid': {
                'id': 'battery_solid',
                'name': '固态电池',
                'aliases': ['全固态电池', '半固态电池'],
                'category': '动力电池',
                'type': 'product'
            },
            'battery_blade': {
                'id': 'battery_blade',
                'name': '刀片电池',
                'aliases': ['刀片'],
                'category': '动力电池',
                'type': 'product',
                'related_company': 'BYD'
            },
            'battery_ctc': {
                'id': 'battery_ctc',
                'name': 'CTC电池',
                'aliases': ['CTC', 'Cell to Chassis', '电芯车身一体化'],
                'category': '动力电池',
                'type': 'product'
            },
            'battery_46series': {
                'id': 'battery_46series',
                'name': '46系列圆柱电池',
                'aliases': ['46系列', '4680', '4695', '大圆柱电池'],
                'category': '动力电池',
                'type': 'product'
            }
        }

        self.products = products

        # 构建别名映射
        for product_id, product_info in products.items():
            for alias in product_info['aliases']:
                self.product_aliases[alias.lower()] = product_id
            # 主名称也作为别名
            self.product_aliases[product_info['name'].lower()] = product_id

        return products

    def create_policy_dictionary(self) -> Dict:
        """
        创建政策词典

        Returns:
            政策词典
        """
        policies = {
            'nev_plan': {
                'id': 'nev_plan',
                'name': '新能源汽车产业发展规划',
                'aliases': ['新能源汽车规划', 'NEV规划'],
                'type': 'policy',
                'issue_date': '2020-11-02'
            },
            'battery_recycling': {
                'id': 'battery_recycling',
                'name': '动力电池回收利用管理办法',
                'aliases': ['电池回收管理', '回收利用办法'],
                'type': 'policy',
                'issue_date': '2022-08-01'
            },
            'carbon_peak': {
                'id': 'carbon_peak',
                'name': '工业领域碳达峰实施方案',
                'aliases': ['碳达峰方案', '工业碳达峰'],
                'type': 'policy',
                'issue_date': '2023-02-15'
            },
            'battery_safety': {
                'id': 'battery_safety',
                'name': 'GB 38031-2020 电动汽车用动力蓄电池安全要求',
                'aliases': ['GB38031', '电池安全标准', '安全要求'],
                'type': 'policy',
                'issue_date': '2020-05-12'
            }
        }

        self.policies = policies
        return policies

    def save_dictionaries(self):
        """保存所有词典到文件"""
        # 保存产品词典
        products_file = self.dictionaries_dir / "products.json"
        with open(products_file, 'w', encoding='utf-8') as f:
            json.dump(self.products, f, ensure_ascii=False, indent=2)

        # 保存政策词典
        policies_file = self.dictionaries_dir / "policies.json"
        with open(policies_file, 'w', encoding='utf-8') as f:
            json.dump(self.policies, f, ensure_ascii=False, indent=2)

        return {
            'products': str(products_file),
            'policies': str(policies_file)
        }

    def find_company(self, text: str) -> Optional[str]:
        """
        在文本中查找公司

        Args:
            text: 文本

        Returns:
            公司ID，未找到返回None
        """
        text_lower = text.lower()

        # 精确匹配别名
        for alias, company_id in self.company_aliases.items():
            if alias in text_lower:
                return company_id

        return None

    def find_product(self, text: str) -> Optional[str]:
        """
        在文本中查找产品

        Args:
            text: 文本

        Returns:
            产品ID，未找到返回None
        """
        text_lower = text.lower()

        for alias, product_id in self.product_aliases.items():
            if alias in text_lower:
                return product_id

        return None

    def find_entities(self, text: str) -> Dict[str, List[str]]:
        """
        在文本中查找所有实体

        Args:
            text: 文本

        Returns:
            实体字典 {'companies': [...], 'products': [...], 'policies': [...]}
        """
        entities = {
            'companies': [],
            'products': [],
            'policies': []
        }

        text_lower = text.lower()

        # 查找公司
        found_companies = set()
        for alias, company_id in self.company_aliases.items():
            if alias in text_lower:
                found_companies.add(company_id)
        entities['companies'] = list(found_companies)

        # 查找产品
        found_products = set()
        for alias, product_id in self.product_aliases.items():
            if alias in text_lower:
                found_products.add(product_id)
        entities['products'] = list(found_products)

        # 查找政策（简单模式匹配）
        for policy_id, policy_info in self.policies.items():
            if policy_info['name'] in text:
                entities['policies'].append(policy_id)

        return entities

    def get_entity_info(self, entity_id: str, entity_type: str = None) -> Optional[Dict]:
        """
        获取实体信息

        Args:
            entity_id: 实体ID
            entity_type: 实体类型 (company/product/policy)

        Returns:
            实体信息字典
        """
        if entity_type == 'company' or not entity_type:
            if entity_id in self.companies:
                return self.companies[entity_id]

        if entity_type == 'product' or not entity_type:
            if entity_id in self.products:
                return self.products[entity_id]

        if entity_type == 'policy' or not entity_type:
            if entity_id in self.policies:
                return self.policies[entity_id]

        return None

    def standardize_entity(self, entity_text: str, entity_type: str = None) -> Dict:
        """
        标准化实体

        Args:
            entity_text: 实体文本
            entity_type: 实体类型提示

        Returns:
            标准化结果 {'id': ..., 'name': ..., 'type': ..., 'status': 'confirmed/pending'}
        """
        entity_text_lower = entity_text.lower()

        # 尝试匹配公司
        if entity_type in [None, 'company']:
            if entity_text_lower in self.company_aliases:
                company_id = self.company_aliases[entity_text_lower]
                return {
                    'id': company_id,
                    'name': self.companies[company_id]['name'],
                    'type': 'company',
                    'status': 'confirmed'
                }

        # 尝试匹配产品
        if entity_type in [None, 'product']:
            if entity_text_lower in self.product_aliases:
                product_id = self.product_aliases[entity_text_lower]
                return {
                    'id': product_id,
                    'name': self.products[product_id]['name'],
                    'type': 'product',
                    'status': 'confirmed'
                }

        # 未找到，标记为待审核
        return {
            'id': f'pending_{entity_text}',
            'name': entity_text,
            'type': entity_type or 'unknown',
            'status': 'pending'
        }


class CanonicalDictionary:
    """V2 entity dictionary: stable IDs, exact aliases, explicit ambiguity.

    Aliases never overwrite one another. An alias claimed by two entities is a
    conflict and fails loading instead of being resolved by string similarity.
    """

    MATCHABLE = ('aliases', 'subsidiary_aliases', 'ambiguous_aliases')

    def __init__(self, data, *, research_company_ids):
        from industry_core.errors import GateError, InputError
        from industry_core.schemas import SCHEMA_VERSION, Entity
        from .text_normalize import simplify
        if not isinstance(data, dict) or data.get('schema_version') != SCHEMA_VERSION:
            raise GateError('Entity dictionary has no supported V2 contract')
        self.version = data.get('dictionary_version')
        if not self.version:
            raise InputError('Entity dictionary version is required')
        self.industry_id = data['industry_id']
        self.issuer_terms = tuple(simplify(t) for t in data.get('issuer_reference_terms', ()))
        self.code_context_terms = tuple(simplify(t) for t in data.get('code_context_terms', ()))
        self.stop_spans = tuple(simplify(row['text']) for row in data.get('stop_spans', ()))
        # Only block the bare issuer self-reference, e.g. 公司 inside 子公司.
        self.issuer_blockers = tuple(simplify(t) for t in data.get('issuer_reference_blockers', ()))
        import re
        # Running page headers repeat the issuer name; they are not statements.
        self.stop_patterns = tuple(re.compile(row['pattern']) for row in data.get('stop_patterns', ()))
        self.entities, self.rows, self.surface = {}, {}, {}
        self.codes = {}
        for row in data['entities']:
            entity_id = row['entity_id']
            if entity_id in self.entities:
                raise InputError(f'Duplicate entity ID {entity_id}')
            entity = Entity(
                entity_id=entity_id, name=row['name'], entity_type=row['entity_type'],
                aliases=tuple(dict.fromkeys(row.get('aliases', ()))), codes=row.get('codes', {}),
                region=row.get('region'), industry_id=self.industry_id,
                alignment_method='dictionary_exact_alias', source_ids=(), status='standard',
            )
            self.entities[entity_id] = entity
            self.rows[entity_id] = row
            for kind in self.MATCHABLE:
                for alias in row.get(kind, ()):
                    key = simplify(alias)
                    if len(key) < 2:
                        raise InputError(f'Alias too short to be unambiguous: {alias}')
                    owner = self.surface.get(key)
                    if owner is not None and owner[0] != entity_id:
                        raise InputError(f'Alias conflict: {alias} claimed by {owner[0]} and {entity_id}')
                    self.surface[key] = (entity_id, kind)
            for code in row.get('codes', {}).values():
                for variant in {code, code.lstrip('0')}:
                    if variant in self.codes and self.codes[variant] != entity_id:
                        raise InputError(f'Code conflict: {code}')
                    self.codes[variant] = entity_id
        # Risk section headings name a risk without the word 风险; they are only
        # matched against heading lines, never against free text.
        self.risk_headings = {}
        for entity_id, row in self.rows.items():
            for alias in row.get('heading_aliases', ()):
                key = simplify(alias)
                if self.risk_headings.get(key, entity_id) != entity_id:
                    raise InputError(f'Risk heading conflict: {alias}')
                self.risk_headings[key] = entity_id
        missing = set(research_company_ids) - set(self.entities)
        if missing:
            raise GateError(f'Research companies lack standard entities: {sorted(missing)}')
        for company in research_company_ids:
            if self.rows[company].get('role') != 'research_company':
                raise InputError(f'{company} must be marked as a research company')
        self.research_company_ids = tuple(research_company_ids)
        # Longest surface first: a full legal name wins over its short alias.
        self.ordered_surface = sorted(self.surface, key=len, reverse=True)

    @classmethod
    def load(cls, path, *, research_company_ids):
        from industry_core.run_context import read_json
        return cls(read_json(path), research_company_ids=research_company_ids)

    def entity(self, entity_id):
        return self.entities[entity_id]

    def entity_type(self, entity_id):
        return self.entities[entity_id].entity_type

    def is_research_company(self, entity_id):
        return entity_id in self.research_company_ids

    def aliases_of(self, entity_id):
        """Unambiguous aliases only; ambiguous ones never expand a query."""
        return tuple(self.rows[entity_id].get('aliases', ())) if entity_id in self.rows else ()

    def context_patterns(self, entity_id):
        return tuple(self.rows[entity_id].get('context_patterns', ()))

    def match_risk_heading(self, name):
        """Exact heading name first, then the longest heading alias it ends with."""
        from .text_normalize import simplify
        key = simplify(name).strip()
        if key in self.risk_headings:
            return self.risk_headings[key]
        for alias in sorted(self.risk_headings, key=len, reverse=True):
            if len(alias) >= 2 and key.endswith(alias):
                return self.risk_headings[alias]
        return None

    def to_records(self):
        return [entity.to_dict() for entity in self.entities.values()]


if __name__ == "__main__":
    # 测试实体词典
    dictionary = EntityDictionary()

    # 创建产品和政策词典
    products = dictionary.create_product_dictionary()
    policies = dictionary.create_policy_dictionary()

    print(f"公司数量: {len(dictionary.companies)}")
    print(f"产品数量: {len(dictionary.products)}")
    print(f"政策数量: {len(dictionary.policies)}")

    # 测试实体识别
    test_text = "宁德时代发布了新一代磷酸铁锂电池产品，而比亚迪的刀片电池也持续迭代升级。"
    entities = dictionary.find_entities(test_text)

    print(f"\n测试文本: {test_text}")
    print(f"识别的公司: {entities['companies']}")
    print(f"识别的产品: {entities['products']}")

    # 保存词典
    files = dictionary.save_dictionaries()
    print(f"\n词典已保存:")
    for key, path in files.items():
        print(f"  {key}: {path}")
