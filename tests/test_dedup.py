import json
import tempfile
import unittest
from pathlib import Path

from my_corpus.dedup import dedup_against, dedup_internal, run_directory_dedup


class TestDedup(unittest.TestCase):
    def test_internal_and_cross_dedup(self):
        base_text = (
            "说实话，我最开始拿到这本书是有点犹豫的。翻开之后发现，它并不是那种堆砌概念的教科书，"
            "而是用极其克制的笔法讲透了普通人在时代变化里的真实选择与代价。"
        )
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            # Douban has 2 near-identical reviews (internal dup)
            (d / "douban_reviews.json").write_text(
                json.dumps(
                    [
                        {"title": "读完这本书的真实感受", "text": base_text + " 补充一段更完整的结语。"},
                        {"title": "读完这本书的感受", "text": base_text},
                    ],
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            # WeChat reposted the same text + 1 unique article
            (d / "wechat_articles.json").write_text(
                json.dumps(
                    [
                        {"title": "公众号同步版", "text": base_text},
                        {"title": "完全独立的新文章", "text": "这是一篇关于如何用 Python 自动化整理播客笔记的全新实战复盘，和上面的书评没有任何关系。"},
                    ],
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            summary = run_directory_dedup(d)
            self.assertEqual(summary["douban"]["after"], 1)
            self.assertEqual(summary["wechat"]["after"], 1)
            self.assertTrue((d / "dedup_removed.md").exists())


if __name__ == "__main__":
    unittest.main()
