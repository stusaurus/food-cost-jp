import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]/'scripts'))
from new_food import parse,rejection,categories

class NewQuantityTests(unittest.TestCase):
    def test_small_bag_noodle_queries_keep_explicit_quantity_rules(self):
        category = next(c for c in categories() if c['id'] == 'bag-noodles')
        self.assertIn('袋麺 5食パック', category['queries'])
        self.assertIn('袋麺 5食×2袋', category['queries'])
        self.assertIn('サッポロ一番 5食 6袋', category['queries'])
        for title, count in [('袋麺 5食パック', 5), ('袋麺 5食×2袋', 10)]:
            self.assertIsNone(rejection('bag-noodles', title))
            self.assertEqual(parse(title, 'bag-noodles')['count'], count)
        self.assertIsNone(parse('袋麺 5食×2袋 合計30食', 'bag-noodles'))
        self.assertIsNotNone(rejection('bag-noodles', '袋麺 選べる 5食パック'))

    def test_explicit_pack_chains(self):
        cases=[('mineral-water','天然水 500ml×24本',24,12000),('mineral-water','天然水 500ml×24本×2箱',48,24000),('mineral-water','天然水 2L×6本',6,12000),('pasta','スパゲッティ 500g×6袋',6,3000),('pasta','スパゲッティ 1kg×5袋',5,5000),('pasta','スパゲッティ 500g×6袋×2箱',12,6000),('granola','グラノーラ 750g×6袋',6,4500),('retort-curry','レトルトカレー 180g×10食',10,1800),('retort-curry','レトルトカレー 200g×10袋×2箱',20,4000),('bag-noodles','袋麺 5食×6袋',30,None),('bag-noodles','袋麺 5食×6袋×2箱',60,None),('bag-noodles','サッポロ一番 5食パック×6袋(30食)',30,None),('bag-noodles','チキンラーメン 5食パック(85g×5食)×6袋',30,None),('bag-noodles','サッポロ一番 5食×6袋 (合計30食)',30,None),('cup-noodles','カップ麺 12個入り',12,None),('cup-noodles','カップ麺 78g×12個',12,None)]
        for cid,title,count,total in cases:
            with self.subTest(title=title):
                q=parse(title,cid);self.assertIsNotNone(q);self.assertEqual(q['count'],count)
                if total:self.assertEqual(q.get('total_weight_g',q.get('total_volume_ml')),total)
    def test_ambiguous_or_unaccounted_quantities_fail(self):
        cases=[('mineral-water','天然水 500ml×24本 2箱'),('mineral-water','天然水 500ml×24本×2箱 計24本'),('mineral-water','天然水 500ml×24本×2箱 2本'),('bag-noodles','袋麺 5食×6袋 6食'),('pasta','スパゲッティ 500g×6袋×2箱 合計6袋'),('mineral-water','天然水 500ml×24本×2'),('mineral-water','天然水 500ml 1L 24本'),('pasta','スパゲッティ 500g 1kg'),('pasta','スパゲッティ 500g×6袋 12袋'),('granola','グラノーラ 選べる 500g×6袋'),('retort-curry','レトルトカレー 180g×10袋 200g×10袋'),('retort-curry','レトルトカレー 1000g×10袋'),('bag-noodles','袋麺 5食×6袋 20食'),('bag-noodles','袋麺 6袋'),('bag-noodles','マルちゃん正麺 5P×2個セット'),('cup-noodles','カップ麺 個数不明'),('cup-noodles','カップ麺 40g×12個'),('cup-noodles','カップ麺 12個×2')]
        for cid,title in cases:
            with self.subTest(title=title):self.assertIsNone(parse(title,cid))
    def test_wrong_types_and_restricted_purchases_fail(self):
        examples={'mineral-water':['炭酸 天然水','天然水 フレーバー','天然水 ウォーターサーバー','天然水 お茶'],'pasta':['スパゲッティ ソース','生パスタ スパゲッティ','冷凍スパゲッティ','スパゲッティ ギフト'],'granola':['グラノーラバー','グラノーラ プロテイン','グラノーラ オートミール','ノースイ ミックスベリーフローズン500g グラノーラのトッピングに'],'retort-curry':['レトルト カレールー','レトルトカレー ご飯付き','レトルトカレー 冷凍'],'bag-noodles':['袋麺 カップ','袋麺 生麺','袋麺 麺のみ','一蘭 ラーメン 博多細麺 5食 袋麺','一風堂監修 袋麺 5食'],'cup-noodles':['カップ麺 ミニ','カップ麺 ビッグ','カップ麺 大盛','麻辣湯 カップ麺 12個 即席春雨 さつま芋麺']}
        for cid,titles in examples.items():
            for title in titles:
                with self.subTest(title=title):self.assertIsNotNone(rejection(cid,title))
        for c in categories():
            for word in ['定期便','初回限定','会員限定','選べる','福袋']:
                self.assertIsNotNone(rejection(c['id'],c['name']+' '+word))

class NewCategoryIntegrationTests(unittest.TestCase):
    def test_assortment_spelling_variants_do_not_enter_comparison(self):
        import build_site as b
        title = '【送料無料】【合計15食詰め合せ】サッポロ一番 しょうゆ みそ しおラーメンセット 袋ラーメン 袋麺 インスタントラーメン インスタント麺 サンヨー食品株式会社'
        c = next(c for c in b.CATEGORIES if c['id']=='bag-noodles')
        for spelling in ('詰め合せ','詰め合わせ','詰合せ','詰合わせ','つめあわせ','アソート'):
            with self.subTest(spelling=spelling):
                name=title.replace('詰め合せ',spelling)
                raw=dict(itemName=name,itemPrice=2248,itemCode='chugokuoroshi:10004564',itemUrl='https://item.rakuten.co.jp/chugokuoroshi/example/',postageFlag=0)
                item,reason=b.normalize_item_with_reason(raw,c)
                self.assertIsNone(item)
                self.assertEqual(reason,'restricted_or_selectable_product')
                self.assertIsNone(parse(name,'bag-noodles'))
        self.assertEqual(parse('サッポロ一番 みそラーメン 5食×6袋','bag-noodles')['count'],30)

    def test_normalization_and_units_for_each_new_category(self):
        import build_site as b
        cases=[('mineral-water','天然水 500ml×24本×2箱','per_liter',100),('pasta','スパゲッティ 500g×6袋','per_100g',80),('granola','グラノーラ 500g×6袋','per_100g',80),('retort-curry','レトルトカレー 180g×10食','per_serving',240),('bag-noodles','サッポロ一番 5食×6袋','per_serving',80),('cup-noodles','カップ麺 78g×12個','per_serving',200)]
        for cid,title,metric,unit in cases:
            c=next(c for c in b.CATEGORIES if c['id']==cid)
            raw=dict(itemName=title,itemPrice=2400,itemCode='shop:'+cid,itemUrl='https://example.com/'+cid,postageFlag=0)
            with self.subTest(category=cid):
                item=b.normalize_item(raw,c);self.assertIsNotNone(item);self.assertAlmostEqual(item['unit_prices'][metric],unit)
                self.assertTrue(item['postage_included'])
                raw['postageFlag']=1;item=b.normalize_item(raw,c);self.assertFalse(item['postage_included'])
                raw['itemName']='【1000円OFFクーポン】'+title;item=b.normalize_item(raw,c);self.assertEqual(item['price'],2400)
    def test_dry_somen_live_category_scope_units_shipping(self):
        import build_site as b
        c = next(c for c in b.CATEGORIES if c['id']=='dry-somen')
        raw = dict(itemName='手延べ素麺 200g×5束',itemPrice=900,
                   itemCode='shop:somen',itemUrl='https://example.com/somen',postageFlag=0)
        item = b.normalize_item(raw,c)
        self.assertIsNotNone(item)
        self.assertEqual(item['quantity']['total_weight_g'],1000)
        self.assertEqual(item['unit_prices']['per_100g'],90)
        self.assertEqual(item['unit_prices']['per_kg'],900)
        self.assertEqual(b.bucket(item,c['id']),'small')
        self.assertTrue(item['postage_included'])
        other = b.normalize_item(dict(raw,itemName='干しそうめん 1kg×2袋',postageFlag=1),c)
        self.assertEqual(b.bucket(other,c['id']),'large')
        self.assertFalse(other['postage_included'])
        for title in ['そうめん 500g','手延べ素麺 半生 500g','乾燥そうめん 500g つゆ セット',
                      '手延べそうめん 500g×2','手延べそうめん 50g×10束 500g',
                      '乾燥そうめん 500g 冷凍','手延べそうめん 500g ひやむぎ',
                      '手延べ素麺 200g ゆで麺','乾燥そうめん 500g 選べる']:
            with self.subTest(title=title):
                self.assertIsNone(b.normalize_item(dict(raw,itemName=title),c))

    def test_cake_flour_live_category_and_reviewed_pack_guard(self):
        import build_site as b
        c=next(c for c in b.CATEGORIES if c['id']=='cake-flour')
        raw=dict(itemName='薄力小麦粉 1kg×3袋',itemPrice=1780,
                 itemCode='shop:flour',itemUrl='https://example.com/flour',postageFlag=0)
        item=b.normalize_item(raw,c)
        self.assertIsNotNone(item)
        self.assertEqual(item['quantity']['total_weight_g'],3000)
        self.assertAlmostEqual(item['unit_prices']['per_100g'],1780/30)
        self.assertEqual(b.bucket(item,c['id']),'large')
        disputed=dict(raw,itemName='ニップン ハート 薄力小麦粉 200g',
                      itemPrice=3402,itemCode='beisia:10206317')
        self.assertEqual(b.normalize_item_with_reason(disputed,c),(None,'reviewed_pack_count_conflict'))
        explicit=b.normalize_item(dict(disputed,itemName='ニップン ハート 薄力小麦粉 200g×18袋'),c)
        self.assertIsNotNone(explicit)
        self.assertEqual(explicit['quantity']['total_weight_g'],3600)
        for title in ['強力粉 1kg','薄力粉 ホットケーキミックス 500g','薄力粉 500g×2','薄力粉 500g 1kg 選べる']:
            self.assertIsNone(b.normalize_item(dict(raw,itemName=title),c))

    def test_dry_udon_live_category_units_and_scope(self):
        import build_site as b
        from test_presentation import NOW
        c=next(c for c in b.CATEGORIES if c['id']=='dry-udon')
        raw=dict(itemName='北海道 うどん 乾麺 200g×5束',itemPrice=800,
                 itemCode='shop:udon',itemUrl='https://example.com/udon',postageFlag=0)
        item=b.normalize_item(raw,c)
        self.assertIsNotNone(item)
        self.assertEqual(item['quantity']['total_weight_g'],1000)
        self.assertEqual(item['unit_prices']['per_100g'],80)
        self.assertEqual(b.bucket(item,c['id']),'small')
        self.assertIn('noindex,follow',b.category_page(c,[item],[],NOW))
        for title in ['うどん 500g','うどん 乾麺 半生 500g','うどん 乾麺 500g つゆ付き','うどん 乾麺 500g×2','うどん 乾麺 500g 冷凍']:
            self.assertIsNone(b.normalize_item(dict(raw,itemName=title),c))

    def test_wakame_live_category_uses_same_conservative_rules(self):
        import build_site as b
        from test_presentation import NOW
        c = next(c for c in b.CATEGORIES if c['id'] == 'dried-wakame')
        rows = []
        for i, (title, price) in enumerate([
                ('韓国産乾燥わかめ 100g×2袋', 980),
                ('国産 乾燥カットわかめ 90g', 1274),
                ('三陸産 乾燥わかめ 100g', 1550)]):
            item = b.normalize_item(dict(itemName=title, itemPrice=price,
                itemCode=f'shop:{i}', itemUrl=f'https://example.com/{i}',
                postageFlag=0, mediumImageUrls=['https://example.com/image.jpg']), c)
            self.assertIsNotNone(item)
            rows.append(item)
        self.assertEqual(rows[0]['unit_prices']['per_100g'], 490)
        self.assertEqual(b.bucket(rows[0], c['id']), 'large')
        self.assertEqual(b.bucket(rows[1], c['id']), 'small')
        self.assertIn(c, b.active_categories({c['id']: (rows, [])}))
        page = b.category_page(c, rows, [], NOW)
        self.assertIn('乾燥わかめ', page)
        self.assertIn('100gあたり', page)
        self.assertIn('水戻し前の乾燥重量', page)
        self.assertIn('content="noindex,follow"', b.category_page(c, rows[:2], [], NOW))
        for title in ['乾燥わかめ 50g×2', '塩蔵 乾燥わかめ 100g', '乾燥わかめ 100g 200g 選べる']:
            self.assertIsNone(b.normalize_item(dict(itemName=title, itemPrice=1000,
                itemUrl='https://example.com/item', postageFlag=0), c))

    def test_sparse_new_category_is_hidden_and_noindex(self):
        import build_site as b
        from test_presentation import sample_item,NOW
        c=next(c for c in b.CATEGORIES if c['id']=='pasta')
        items=[sample_item('pasta',1),sample_item('pasta',2)]
        self.assertNotIn(c,b.active_categories({'pasta':(items,[])}))
        page=b.category_page(c,items,[],NOW);self.assertIn('content="noindex,follow"',page)
    def test_new_category_seo_and_four_department_navigation(self):
        import build_site as b
        from test_presentation import sample_item,NOW
        results={c['id']:([sample_item(c['id'],i) for i in range(1,5)],[]) for c in b.CATEGORIES}
        page=b.home_page(results,NOW)
        self.assertEqual(page.count('class="aisle-card"'),4)
        self.assertEqual(page.count('class="finder-aisle"'),4)
        for c in b.CATEGORIES:
            cat=b.category_page(c,*results[c['id']],NOW)
            for schema in ['BreadcrumbList','ItemList','FAQPage']:
                self.assertIn(schema,cat)
            self.assertIn('categories/'+c['id']+'/',cat)
            self.assertIn('data-finder-category="'+c['id']+'"',page)
    def test_water_signature_and_history_reset_are_size_sensitive(self):
        import build_site as b
        from product_quality import quantity_signature
        a=parse('天然水 500ml×24本','mineral-water');d=parse('天然水 1L×12本','mineral-water')
        self.assertNotEqual(quantity_signature('mineral-water',a),quantity_signature('mineral-water',d))
    def test_optimization_audit_exposes_fetch_and_exclusions(self):
        import build_site as b
        from test_presentation import NOW
        audits={'pasta':dict(fetched=90,normalized=30,reasons={'ambiguous_quantity':4})}
        report=b.optimization_report({},[],NOW,audits)
        self.assertEqual(report['inventory']['pasta']['quality_audit']['fetched'],90)
        self.assertEqual(report['inventory']['pasta']['publication_status'],'deferred_insufficient_safe_inventory')
