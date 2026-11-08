"""
Week 7 Day 3-4: RAG系统实现
包含文本向量化、向量数据库、检索系统
"""
import pandas as pd
import numpy as np
import os
import pickle


class RAGSystem:
    """
    RAG (Retrieval-Augmented Generation) 系统

    功能：
    1. 文本向量化（sentence-transformers）
    2. 向量数据库（Faiss）
    3. 相似度检索
    4. 上下文整合
    """

    def __init__(self, model_name='paraphrase-multilingual-MiniLM-L12-v2'):
        """
        初始化RAG系统

        Parameters:
        -----------
        model_name : str
            sentence-transformers模型名称
        """
        self.model_name = model_name
        self.model = None
        self.index = None
        self.texts = []
        self.metadata = []

        print("[RAGSystem] RAG系统初始化")
        print(f"  模型: {model_name}")

    def initialize_model(self):
        """初始化向量模型"""
        print("\n[1/4] 加载向量模型...")

        try:
            from sentence_transformers import SentenceTransformer
            self.model = SentenceTransformer(self.model_name)
            print(f"  [OK] 模型加载成功")
            print(f"  向量维度: {self.model.get_sentence_embedding_dimension()}")
            return True
        except ImportError:
            print("  [Error] sentence-transformers未安装")
            print("  请运行: pip install sentence-transformers")
            return False
        except Exception as e:
            print(f"  [Error] 模型加载失败: {str(e)}")
            return False

    def load_text_data(self, data_dir='data/text'):
        """
        加载文本数据

        Parameters:
        -----------
        data_dir : str
            文本数据目录

        Returns:
        --------
        pd.DataFrame
            合并后的文本数据
        """
        print("\n[2/4] 加载文本数据...")

        all_texts = []

        # 加载财报
        report_path = os.path.join(data_dir, 'financial_reports.csv')
        if os.path.exists(report_path):
            df_reports = pd.read_csv(report_path, encoding='utf-8-sig')
            print(f"  财报: {len(df_reports)} 条")
            all_texts.append(df_reports)

        # 加载新闻
        news_path = os.path.join(data_dir, 'news.csv')
        if os.path.exists(news_path):
            df_news = pd.read_csv(news_path, encoding='utf-8-sig')
            print(f"  新闻: {len(df_news)} 条")
            all_texts.append(df_news)

        # 加载公告
        ann_path = os.path.join(data_dir, 'announcements.csv')
        if os.path.exists(ann_path):
            df_ann = pd.read_csv(ann_path, encoding='utf-8-sig')
            print(f"  公告: {len(df_ann)} 条")
            all_texts.append(df_ann)

        if len(all_texts) == 0:
            print("  [Error] 未找到文本数据")
            return pd.DataFrame()

        # 合并
        df_all = pd.concat(all_texts, ignore_index=True)
        print(f"  [OK] 总计: {len(df_all)} 条")

        return df_all

    def build_vector_index(self, df_texts, save_path='data/text/faiss_index'):
        """
        构建向量索引

        Parameters:
        -----------
        df_texts : pd.DataFrame
            文本数据
        save_path : str
            索引保存路径（不含扩展名）

        Returns:
        --------
        bool
            是否成功
        """
        print("\n[3/4] 构建向量索引...")

        if self.model is None:
            print("  [Error] 模型未加载")
            return False

        if len(df_texts) == 0:
            print("  [Error] 文本数据为空")
            return False

        # 提取文本和元数据
        self.texts = df_texts['content'].fillna('').tolist()
        self.metadata = df_texts[['stock_code', 'date']].to_dict('records')

        print(f"  文本数量: {len(self.texts)}")

        # 向量化
        print("  正在向量化...")
        try:
            embeddings = self.model.encode(
                self.texts,
                batch_size=32,
                show_progress_bar=True,
                convert_to_numpy=True
            )
            print(f"  [OK] 向量化完成，维度: {embeddings.shape}")
        except Exception as e:
            print(f"  [Error] 向量化失败: {str(e)}")
            return False

        # 构建Faiss索引
        print("  构建Faiss索引...")
        try:
            import faiss

            dimension = embeddings.shape[1]
            self.index = faiss.IndexFlatL2(dimension)
            self.index.add(embeddings.astype('float32'))

            print(f"  [OK] 索引构建完成")
            print(f"  索引大小: {self.index.ntotal} 个向量")

        except ImportError:
            print("  [Error] faiss未安装")
            print("  请运行: pip install faiss-cpu")
            return False
        except Exception as e:
            print(f"  [Error] 索引构建失败: {str(e)}")
            return False

        # 保存索引
        print("  保存索引...")
        try:
            os.makedirs(os.path.dirname(save_path), exist_ok=True)

            # 保存Faiss索引
            import faiss
            faiss.write_index(self.index, f"{save_path}.bin")

            # 保存文本和元数据
            with open(f"{save_path}_texts.pkl", 'wb') as f:
                pickle.dump({'texts': self.texts, 'metadata': self.metadata}, f)

            print(f"  [OK] 索引已保存: {save_path}.bin")
            print(f"  [OK] 文本已保存: {save_path}_texts.pkl")

        except Exception as e:
            print(f"  [Error] 保存失败: {str(e)}")
            return False

        return True

    def load_index(self, index_path='data/text/faiss_index'):
        """
        加载已有索引

        Parameters:
        -----------
        index_path : str
            索引路径（不含扩展名）

        Returns:
        --------
        bool
            是否成功
        """
        print("\n[加载索引]")

        try:
            import faiss

            # 加载Faiss索引
            self.index = faiss.read_index(f"{index_path}.bin")
            print(f"  [OK] Faiss索引加载: {self.index.ntotal} 个向量")

            # 加载文本和元数据
            with open(f"{index_path}_texts.pkl", 'rb') as f:
                data = pickle.load(f)
                self.texts = data['texts']
                self.metadata = data['metadata']

            print(f"  [OK] 文本数据加载: {len(self.texts)} 条")

            return True

        except FileNotFoundError:
            print(f"  [Error] 索引文件不存在: {index_path}")
            return False
        except Exception as e:
            print(f"  [Error] 加载失败: {str(e)}")
            return False

    def retrieve(self, query, top_k=5):
        """
        检索相似文本

        Parameters:
        -----------
        query : str
            查询文本
        top_k : int
            返回top-k个结果

        Returns:
        --------
        list, list
            检索到的文本列表和对应的相似度分数
        """
        if self.model is None:
            print("[Error] 模型未加载")
            return [], []

        if self.index is None:
            print("[Error] 索引未构建")
            return [], []

        # 查询向量化
        query_vec = self.model.encode([query], convert_to_numpy=True)

        # 检索
        distances, indices = self.index.search(query_vec.astype('float32'), top_k)

        # 整理结果
        results = []
        scores = []

        for i, idx in enumerate(indices[0]):
            if idx < len(self.texts):
                result = {
                    'text': self.texts[idx],
                    'stock_code': self.metadata[idx]['stock_code'],
                    'date': self.metadata[idx]['date'],
                    'distance': float(distances[0][i]),
                    'similarity': 1 / (1 + float(distances[0][i]))  # 转换为相似度
                }
                results.append(result)
                scores.append(result['similarity'])

        return results, scores

    def retrieve_with_filter(self, query, stock_code=None, date_range=None, top_k=5):
        """
        带过滤条件的检索

        Parameters:
        -----------
        query : str
            查询文本
        stock_code : str, optional
            股票代码过滤
        date_range : tuple, optional
            日期范围 (start_date, end_date)
        top_k : int
            返回数量

        Returns:
        --------
        list, list
            过滤后的结果和分数
        """
        # 先检索更多结果
        results, scores = self.retrieve(query, top_k=top_k*3)

        # 过滤
        filtered_results = []
        filtered_scores = []

        for result, score in zip(results, scores):
            # 股票代码过滤
            if stock_code and result['stock_code'] != stock_code:
                continue

            # 日期范围过滤
            if date_range:
                start_date, end_date = date_range
                if not (start_date <= result['date'] <= end_date):
                    continue

            filtered_results.append(result)
            filtered_scores.append(score)

            # 达到top_k数量
            if len(filtered_results) >= top_k:
                break

        return filtered_results, filtered_scores


def main():
    """测试RAG系统"""
    print("="*70)
    print("Week 7 Day 3-4: RAG System Test")
    print("="*70)

    # 初始化RAG系统
    rag = RAGSystem()

    # 1. 加载模型
    if not rag.initialize_model():
        print("\n[警告] 模型加载失败，无法继续")
        print("请先安装: pip install sentence-transformers")
        return

    # 2. 加载文本数据
    df_texts = rag.load_text_data('data/text')
    if len(df_texts) == 0:
        print("\n[Error] 没有文本数据")
        return

    # 3. 构建向量索引
    success = rag.build_vector_index(df_texts)
    if not success:
        print("\n[Error] 索引构建失败")
        return

    # 4. 测试检索
    print("\n[4/4] 测试检索功能...")
    print("="*70)

    test_queries = [
        "贵州茅台业绩增长",
        "净利润增长",
        "股东增持",
    ]

    for query in test_queries:
        print(f"\n查询: {query}")
        print("-"*70)

        results, scores = rag.retrieve(query, top_k=3)

        if len(results) == 0:
            print("  未找到结果")
            continue

        for i, (result, score) in enumerate(zip(results, scores)):
            print(f"\n  结果 {i+1} (相似度: {score:.4f})")
            print(f"    股票: {result['stock_code']}")
            print(f"    日期: {result['date']}")
            print(f"    内容: {result['text'][:100]}...")

    print("\n" + "="*70)
    print("RAG系统测试完成！")
    print("="*70)


if __name__ == '__main__':
    main()
