/* Stock-aware box-size and product planning on the 24-meal comparison guide. */
(function () {
  'use strict';
  function calculate(count, price, mealsPerDay, periodDays = 30) {
    if (![count, price, mealsPerDay, periodDays].every(Number.isInteger) ||
        count < 1 || count > 10000 || price < 1 ||
        mealsPerDay < 1 || mealsPerDay > 24 || periodDays < 1 || periodDays > 366) {
      return null;
    }
    const mealsNeeded = mealsPerDay * periodDays;
    const boxes = Math.ceil(mealsNeeded / count);
    return {
      daysPerBox: count / mealsPerDay,
      mealsNeeded,
      boxes,
      purchaseTotal: boxes * price,
      remainingMeals: boxes * count - mealsNeeded,
      oneMealPrice: price / count,
      consumptionCost: mealsNeeded * price / count
    };
  }

  // Keep the established stock-free formula intact for existing integrations.
  // Stock is an explicit, non-persisted user input in meal units, not boxes.
  function calculateWithStock(count, price, mealsPerDay, stockMeals = 0, periodDays = 30) {
    const baseline = calculate(count, price, mealsPerDay, periodDays);
    if (!baseline || !Number.isSafeInteger(stockMeals) ||
        stockMeals < 0 || stockMeals > 100000) return null;
    const shortage = Math.max(0, baseline.mealsNeeded - stockMeals);
    const boxes = Math.ceil(shortage / count);
    return {
      ...baseline,
      stockMeals,
      shortage,
      boxes,
      purchaseTotal: boxes * price,
      remainingMeals: stockMeals + boxes * count - baseline.mealsNeeded,
      consumptionCost: shortage * price / count,
      noBuy: boxes === 0
    };
  }

  function compareSizes(offers, grams, mealsPerDay, stockMeals, periodDays = 30) {
    const bestBySize = new Map();
    for (const offer of offers) {
      if (offer.grams !== grams) continue;
      const plan = calculateWithStock(offer.count, offer.price, mealsPerDay, stockMeals, periodDays);
      if (!plan) continue;
      const previous = bestBySize.get(offer.count);
      if (!previous || offer.price < previous.price) {
        bestBySize.set(offer.count, { ...offer, ...plan });
      }
    }
    const exact = bestBySize.get(24);
    bestBySize.delete(24);
    const alternatives = [...bestBySize.values()].sort((a, b) =>
      a.purchaseTotal - b.purchaseTotal || a.remainingMeals - b.remainingMeals || a.count - b.count
    );
    return { exact, alternatives };
  }

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = { calculate, calculateWithStock, compareSizes };
  }
  if (typeof document === 'undefined') return;

  const root = document.querySelector('[data-rice-planner]');
  if (!root) return;
  const input = root.querySelector('#rice-meals-day');
  const mealChoices = [...root.querySelectorAll('[data-rice-meal-choice]')];
  const periodInput = root.querySelector('[data-rice-period-input]');
  const stockInput = root.querySelector('[data-rice-stock-input]');
  const select = root.querySelector('[data-rice-planner-product]');
  const weight = root.querySelector('[data-rice-planner-weight]');
  const sizeResults = root.querySelector('[data-rice-size-results]');
  const sizeOffers = root.querySelector('[data-rice-size-offers]');
  const sizeSummary = root.querySelector('[data-rice-size-summary]');
  const sizeTemplate = root.querySelector('[data-rice-size-template]');
  const offers = weight ? JSON.parse(root.querySelector('[data-rice-size-data]').textContent) : [];
  const form = root.querySelector('[data-rice-planner-form]');
  const results = root.querySelector('[data-rice-planner-results]');
  const error = root.querySelector('[data-rice-planner-error]');
  const shop = root.querySelector('[data-rice-planner-buy]');
  const lookup = name => root.querySelector('[data-rice-' + name + ']');
  const yen = value => '¥' + Number(value).toLocaleString('ja-JP', {
    maximumFractionDigits: 1
  });
  const formattedDays = n => n.toLocaleString('ja-JP', { maximumFractionDigits: 1 }) + '日';
  const validRakuten = url => {
    try {
      const parsed = new URL(url);
      return parsed.protocol === 'https:' &&
        (parsed.hostname === 'rakuten.co.jp' || parsed.hostname.endsWith('.rakuten.co.jp'));
    } catch (_) { return false; }
  };

  function sizeCard(plan, cheapestUnit, cheapestTotal) {
    const card = sizeTemplate.content.cloneNode(true);
    const values = {
      count: plan.count + '食入り',
      boxes: plan.boxes + '箱',
      total: yen(plan.purchaseTotal),
      left: plan.remainingMeals.toLocaleString('ja-JP') + '食',
      unit: yen(plan.oneMealPrice),
      product: plan.name + (plan.shop ? ' ｜ ' + plan.shop : '')
    };
    for (const [field, value] of Object.entries(values)) {
      card.querySelector('[data-rice-size-' + field + ']').textContent = value;
    }
    const awards = [];
    if (plan.oneMealPrice === cheapestUnit) awards.push('1食単価最安');
    if (plan.purchaseTotal === cheapestTotal) awards.push('支払総額最安');
    const badge = card.querySelector('[data-rice-size-awards]');
    if (badge) {
      badge.textContent = awards.join('・');
      badge.hidden = awards.length === 0;
    }
    card.firstElementChild.dataset.riceBoxSize = plan.count;
    const link = card.querySelector('a');
    link.href = plan.url;
    link.title = plan.name;
    link.dataset.productId = plan.id;
    link.dataset.productName = plan.name;
    link.dataset.unitPrice = plan.oneMealPrice.toFixed(6);
    return card;
  }

  function sizeMessage(message) {
    const note = document.createElement('p');
    note.className = 'rice-planner-detail';
    note.textContent = message;
    return note;
  }

  let renderedSizeInputs;
  function updateSizes(used, stockMeals, periodDays, valid) {
    if (!sizeResults) return;
    const inputs = valid ? [used, stockMeals, periodDays, weight.value].join('/') : null;
    // Moving focus off an edited input fires change before a purchase link's click.
    // Keep the rendered link in place if input already rendered the same result.
    if (inputs === renderedSizeInputs) return;
    renderedSizeInputs = inputs;
    sizeResults.hidden = !valid;
    sizeOffers.replaceChildren();
    if (!valid) return;

    const needed = used * periodDays;
    const shortage = Math.max(0, needed - stockMeals);
    const grams = Number(weight.value);
    if (shortage === 0) {
      sizeSummary.textContent = '買い足し不要。0箱・支払総額 ¥0・' + periodDays + '日後の余り ' +
        (stockMeals - needed).toLocaleString('ja-JP') + '食。';
      return;
    }

    const { exact, alternatives } = compareSizes(offers, grams, used, stockMeals, periodDays);
    const cheapestOther = alternatives[0];
    const summary = '1食' + weight.value + 'g・' + periodDays + '日分（' + needed + '食）のうち、不足 ' + shortage + '食。';
    if (!exact && !cheapestOther) {
      sizeSummary.textContent = summary + ' 比較可能な商品はありません。';
      return;
    }

    if (exact && cheapestOther) {
      const difference = exact.purchaseTotal - cheapestOther.purchaseTotal;
      sizeSummary.textContent = summary + (difference === 0
        ? ' 24食入りと' + cheapestOther.count + '食入りの支払総額は同じです。'
        : ' 支払総額は' + (difference > 0 ? cheapestOther.count : 24) + '食入りが' +
          yen(Math.abs(difference)) + '安くなります。');
    } else {
      sizeSummary.textContent = summary;
    }
    const plans = exact ? [exact, ...alternatives] : alternatives;
    const cheapestUnit = Math.min(...plans.map(plan => plan.oneMealPrice));
    const cheapestTotal = Math.min(...plans.map(plan => plan.purchaseTotal));
    const renderCard = plan => sizeCard(plan, cheapestUnit, cheapestTotal);
    sizeOffers.append(exact ? renderCard(exact) : sizeMessage('この重さの24食入りは掲載されていません。'));
    if (!cheapestOther) {
      sizeOffers.append(sizeMessage('この重さの他の箱サイズは掲載されていません。'));
    }
    sizeOffers.append(...alternatives.map(renderCard));
  }

  function update(track) {
    const rawMeal = input.value.trim();
    mealChoices.forEach(button => button.setAttribute(
      'aria-pressed', String(rawMeal === button.dataset.riceMealChoice)
    ));
    const option = select?.selectedOptions[0];
    const used = /^\d+$/.test(rawMeal) ? Number(rawMeal) : NaN;
    const stockRaw = stockInput.value.trim();
    const stockMeals = /^\d+$/.test(stockRaw) ? Number(stockRaw) : NaN;
    const rawPeriod = periodInput?.value.trim() ?? '30';
    const periodDays = /^\d+$/.test(rawPeriod) ? Number(rawPeriod) : NaN;
    const validPeriod = Number.isInteger(periodDays) && periodDays >= 1 && periodDays <= 90;
    const count = Number(option?.dataset.count);
    const price = Number(option?.dataset.price);
    const data = calculateWithStock(count, price, used, stockMeals, periodDays);
    const dest = option?.dataset.productUrl;
    const validMeals = Number.isInteger(used) && used >= 1 && used <= 24;
    const validStock = Number.isSafeInteger(stockMeals) && stockMeals >= 0 && stockMeals <= 100000;
    const valid = validMeals && validStock && validPeriod;
    const validProduct = Boolean(valid && data && dest && validRakuten(dest));
    updateSizes(used, stockMeals, periodDays, valid);
    error.hidden = valid && (Boolean(sizeResults) || validProduct);
    input.setAttribute('aria-invalid', String(!validMeals));
    periodInput?.setAttribute('aria-invalid', String(!validPeriod));
    stockInput.setAttribute('aria-invalid', String(!validStock));
    if (!results) return;
    results.hidden = !validProduct;
    shop.hidden = !validProduct || data.noBuy;
    if (!validProduct) return;

    lookup('days').textContent = formattedDays(data.daysPerBox);
    lookup('shortage').textContent = data.shortage.toLocaleString('ja-JP') + '食';
    lookup('recommendation').textContent = data.noBuy
      ? '今は買い足し不要です。手持ちの' + stockMeals.toLocaleString('ja-JP') + '食で予定分をまかなえます。'
      : '手持ちを差し引くと' + data.shortage.toLocaleString('ja-JP') + '食不足します。購入時は' + data.boxes.toLocaleString('ja-JP') + '箱分の金額が必要です。';
    lookup('boxes').textContent = data.boxes.toLocaleString('ja-JP') + '箱';
    lookup('purchase').textContent = yen(data.purchaseTotal);
    lookup('leftover').textContent = data.remainingMeals.toLocaleString('ja-JP') + '食';
    lookup('unit').textContent = yen(data.oneMealPrice);
    const grams = Number(option.dataset.grams);
    lookup('detail').textContent =
      '1食 ' + grams.toLocaleString('ja-JP') + 'g。買い足し対象の' +
      data.shortage.toLocaleString('ja-JP') + '食分の価格換算は' +
      yen(data.consumptionCost) + '。箱単位の購入総額とは異なります。';

    shop.href = dest;
    shop.dataset.productId = option.dataset.productId;
    shop.dataset.productName = option.dataset.productName;
    shop.dataset.unitPrice = option.dataset.unitPrice;
    shop.dataset.rank = option.dataset.rank;

    if (track && typeof window.foodCostTrack === 'function') {
      // Do not transmit household meal counts or other numeric user inputs.
      window.foodCostTrack('usage_planner_use', {
        category_id: 'pack-rice',
        page_path: location.pathname,
        tool_id: 'pack_rice_24_meals',
        input_valid: true,
        product_id: option.dataset.productId
      });
    }
  }

  // The legacy fixed "shopping memo" button must not cover calculator results.
  const floatingMemo = document.querySelector('.saved-fab');
  if (floatingMemo && typeof IntersectionObserver !== 'undefined') {
    const observer = new IntersectionObserver(entries => {
      const occludes = entries.some(entry => entry.isIntersecting);
      floatingMemo.classList.toggle('rice-planner-occluded', occludes);
      if (occludes) {
        floatingMemo.setAttribute('aria-hidden', 'true');
        floatingMemo.setAttribute('tabindex', '-1');
      } else {
        floatingMemo.removeAttribute('aria-hidden');
        floatingMemo.removeAttribute('tabindex');
      }
    }, { rootMargin: '-15px 0px -15px 0px', threshold: 0 });
    observer.observe(root);
  }

  mealChoices.forEach(button => button.addEventListener('click', () => {
    const meal = Number(button.dataset.riceMealChoice);
    if (![1, 2, 3, 4].includes(meal)) return;
    input.value = String(meal);
    update(true);
  }));
  form.addEventListener('submit', e => { e.preventDefault(); update(true); });
  input.addEventListener('input', () => update(false));
  periodInput?.addEventListener('input', () => update(false));
  periodInput?.addEventListener('change', () => update(true));
  stockInput.addEventListener('input', () => update(false));
  stockInput.addEventListener('change', () => update(true));
  input.addEventListener('change', () => update(true));
  select?.addEventListener('change', () => {
    if (weight && select.selectedOptions.length) weight.value = select.selectedOptions[0].dataset.grams;
    update(true);
  });
  weight?.addEventListener('change', () => {
    if (select) {
      const matching = [...select.options].find(option => option.dataset.grams === weight.value);
      if (matching) select.value = matching.value;
    }
    update(true);
  });
  update(false);
})();
