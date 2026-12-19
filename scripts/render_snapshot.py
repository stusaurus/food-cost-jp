"""Replay current rules against the saved API snapshot without redating prices."""
import json
import os
from datetime import datetime
from pathlib import Path
import shutil
import build_site as build
from price_history import apply_price_history, load_price_history

def main():
    build.GA_ID = os.environ.get('GA_MEASUREMENT_ID', 'G-GFVSZ8YDQ5')
    snapshot = json.loads(Path('data/products.json').read_text())
    updated = datetime.fromisoformat(snapshot['generated_at'])
    results, excluded, corrected = {}, [], []
    archived_history = load_price_history(Path('data/price-history.json'))
    published_history = build.public_price_history(archived_history)
    # Keep the historical input file intact; apply replay signals to an independent copy.
    from copy import deepcopy
    history = deepcopy(published_history)
    for c in build.CATEGORIES:
        # New category has no historical data until the first successful live build.
        # Only this explicit migration may be empty; missing existing categories fail.
        if c['id'] in {'dried-wakame','dry-udon','cake-flour','dry-somen'}:
            snapshot['categories'].setdefault(c['id'], {'included': [], 'shipping_unknown': []})
        payload = snapshot['categories'][c['id']]
        groups = {'included': [], 'shipping_unknown': []}
        for key in groups:
            for x in payload[key]:
                raw = dict(itemName=x['raw_name'],itemPrice=x['price'],itemCode=x['id'],shopName=x['shop'],affiliateUrl=x['url'],postageFlag=0 if key=='included' else 1,mediumImageUrls=[x['image']],itemCaption=x.get('shipping_caption_evidence',''))
                item, reason = build.normalize_item_with_reason(raw,c)
                if reason:
                    excluded.append((c['id'],x['id'],reason)); continue
                if item['quantity'] != x['quantity']: corrected.append((c['id'],x['id']))
                group = "included" if item["postage_included"] else "shipping_unknown"
                groups[group].append(item)
        for key, accepted in groups.items():
            accepted.sort(key=lambda x:(x['unit_prices'][c['primary']],x['price']))
            payload[key] = accepted
        results[c['id']] = (payload['included'],payload['shipping_unknown'])
        apply_price_history(history,c,payload['included']+payload['shipping_unknown'],updated.date())
    output=build.OUT;output.mkdir(exist_ok=True)
    shutil.copytree('assets',output/'assets',dirs_exist_ok=True)
    shutil.copytree('data',output/'data',dirs_exist_ok=True)
    (output/'data/products.json').write_text(json.dumps(snapshot,ensure_ascii=False,indent=2))
    if published_history is not archived_history:
        (output/'data/price-history.json').write_text(json.dumps(published_history,ensure_ascii=False,indent=2))
    build.render_pages(results,updated)
    print(f'Replayed snapshot at original timestamp {snapshot["generated_at"]}; exclusions={excluded}; quantity corrections={corrected}')
if __name__=='__main__': main()
