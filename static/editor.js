const editor = document.querySelector('#editor');
const $ = selector => editor.querySelector(selector);
const {restaurant, dish, score, vote, comment, current} = editor.elements;
const slider = $('#slider');
const submit = $('.primary');
const picker = $('input[type=file]');
const preview = $('#previews');
const error = $('#error');
let images = [...preview.querySelectorAll('[data-id]')].map(el => ({id: Number(el.dataset.id)}));
let removed = [], entries = {}, serial = 0, loading = false, busy = false;
const rating = !!restaurant;
const commentPattern = rating && new RegExp($('#dish-warning').dataset.pattern);
const submitLabel=submit.textContent;
const shops = rating ? [...$('#shops').options] : [];
function shopKey() {
  const field = editor.elements.shop_id;
  const raw = restaurant.value.trim();
  const chosen = shops.find(o => field.value ? o.dataset.id === field.value : o.value === raw);
  if (chosen) {
    field.value = chosen.dataset.id;
    restaurant.value = chosen.dataset.title;
    editor.elements.kind.value = chosen.dataset.kind;
    $('#selected-kind').textContent = chosen.dataset.label;
    $('#selected-kind').className = 'tag kind ' + chosen.dataset.kind;
  }
  $('#selected-kind').hidden = !chosen;
  $('#kinds').hidden = $('#kinds').disabled = !!chosen || !!editor.dataset.locked;
  const kind = editor.elements.kind.value;
  const match = chosen || shops.find(o => o.dataset.title === raw && o.dataset.kind === kind);
  return match ? match.dataset.id : JSON.stringify([raw,kind]);
}
let selected = rating ? [shopKey(), dish.value.trim()] : [];
const update = () => { submit.disabled = loading || busy; };

function sync() {
  if (!rating) return;
  const suspicious = !current.value && commentPattern.test(dish.value.trim());
  $('#dish-warning').hidden = !suspicious;
  $('#move-comment').hidden = !suspicious || loading || Object.hasOwn(entries, '');
  editor.elements.confirm_dish.required = suspicious;
  $('#tags').hidden=!dish.value.trim();
  slider.value = score.value;
  slider.style.setProperty('--pct', Number(slider.value)*10 + '%');
  for (const btn of editor.querySelectorAll('[data-vote]'))
    btn.setAttribute('aria-pressed', String(vote.value === btn.dataset.vote));
  $('#hint').textContent = current.value ? '已载入你的原评价，保存后将更新。' :
    (dish.value.trim() ? '这条评价将计入菜品评分。' : '餐厅评分优先于菜品均分');
}
if (rating) {
$('#move-comment').onclick = () => {
  if (loading || busy || current.value || Object.hasOwn(entries, '')) return;
  const text = [comment.value, dish.value.trim()].filter(Boolean).join('\n');
  if (text.length > comment.maxLength) {
    error.textContent = '评论过长，请先缩短内容。';
    return;
  }
  comment.value = text;
  dish.value = '';
  dish.dispatchEvent(new Event('input', {bubbles:true}));
  error.textContent = '';
  comment.focus();
};
slider.oninput = () => {score.value = Number(slider.value).toFixed(1); sync();};
score.oninput = sync;
editor.querySelectorAll('[data-point]').forEach(btn => btn.onclick = () => {
  score.value = Number(btn.dataset.point).toFixed(1); sync();
});
editor.querySelectorAll('[data-vote]').forEach(btn => btn.onclick = () => {
  vote.value = vote.value === btn.dataset.vote ? '' : btn.dataset.vote; sync();
});

}
function renderPhotos() {
  preview.querySelectorAll('div').forEach(el => el.remove());
  images.forEach((item, index) => {
    const div = document.createElement('div');
    const img = new Image();
    img.alt = '配图 ' + (index + 1);
    img.src = item.id ? '/photo/' + item.id + '/thumb/?v=2' : item.url;
    img.onerror = () => {img.alt = '待转码';};
    const btn = document.createElement('button');
    btn.type = 'button'; btn.textContent = '×'; btn.ariaLabel = '移除图片';
    btn.onclick = () => {
      if (item.id) removed.push(item.id);
      else URL.revokeObjectURL(item.url);
      images.splice(index,1); renderPhotos();
    };
    div.append(img,btn);
    preview.append(div);
  });
  $('#photo-actions').hidden = images.length >= 3;
  $('#icon-options').hidden = rating && images.length > 0;
}

function loadTarget() {
  const next = [shopKey(),dish.value.trim()];
  if (selected[0] === next[0] && selected[1] === next[1]) return;
  selected = next;
  editor.elements.confirm_dish.checked = false;
  const record = Object.hasOwn(entries,next[1]) ? entries[next[1]] : null;
  if (current.value || record?.pk) {
    current.value = record?.pk || '';
    editor.elements.icon.value = record?.icon || '';
    score.value = record?.score ?? '7.0';
    editor.elements.tags.value = (record?.tags || []).join(' ');
    comment.value = record?.comment || '';
    vote.value = record?.vote || '';
    images.filter(i => i.url).forEach(i => URL.revokeObjectURL(i.url));
    images = (record?.photos || []).map(id => ({id}));
    removed = []; renderPhotos();
  }
  sync();
}

// Keep typing suggestions, with a separate native picker for the full list.
function populatePicker(input, values) {
  const menu = input.closest('.lookup').querySelector('select');
  menu.replaceChildren(new Option(menu.ariaLabel || menu.getAttribute('aria-label'), ''),
    ...values.map(value => new Option(value, value)));
  menu.options[0].disabled = true;
  menu.hidden = !values.length;
  menu.onchange = () => {
    input.value = menu.value;
    menu.selectedIndex = 0;
    input.dispatchEvent(new Event('input', {bubbles:true}));
  };
}

async function refresh() {
  const id = ++serial;
  loading = true; update();
  const name = shopKey();
  populatePicker(dish, []);
  $('#dishes').replaceChildren();
  try {
    const matched = shops.some(o => o.dataset.id === name);
    const data = matched ? await (await fetch('/options/?shop_id='+encodeURIComponent(name))).json()
      : {existing:{},dishes:[]};
    if (serial !== id) return;
    entries = data.existing;
    $('#dishes').replaceChildren(...data.dishes.map(label => new Option(label,label)));
    populatePicker(dish, data.dishes);
    loadTarget();
    error.textContent = '';
  } catch {
    error.textContent = '读取原评价失败，请刷新重试。';
  } finally {
    if (serial === id) {loading = false; update(); sync();}
  }
}
if (rating && !editor.dataset.locked) {
  populatePicker(restaurant, shops.map(option => option.value));
  $('#kinds').onchange=()=>{dish.value=''; refresh();};
  restaurant.oninput = () => {editor.elements.shop_id.value = ''; dish.value = ''; refresh();};
  dish.oninput = () => {if (!loading) loadTarget();};
  refresh();
}
renderPhotos(); sync();

picker.onchange = () => {
  const files = [...picker.files];
  picker.value = '';
  if (images.length + files.length > 3) {error.textContent = '每条最多放 3 张图片。'; return;}
  if (files.some(file => file.size > 10 * 1024 * 1024)) {
    error.textContent = '图片过大，请选择较小的照片。';
    return;
  }
  error.textContent = '';
  for (const file of files) images.push({file, url: URL.createObjectURL(file)});
  renderPhotos();
};

editor.onsubmit = async e => {
  e.preventDefault();
  if (loading || busy) return;
  const body = new FormData(editor);
  for (const item of images) if (item.file) body.append('photos',item.file,'upload');
  for (const id of removed) body.append('remove',id);
  busy = true; update(); submit.textContent = '保存中…';
  try {
    const response = await fetch(location.href,{method:'POST',body,headers:{Accept:'application/json'}});
    if (response.redirected) {error.textContent='登录已过期，请在其他标签页登录后重试。'; return;}
    if (response.headers.get('content-type')?.startsWith('application/json')) {
      location.assign((await response.json()).location); return;
    }
    const result = new DOMParser().parseFromString(await response.text(),'text/html');
    error.textContent = [...result.querySelectorAll('.errorlist li')].map(el => el.textContent).join(' ') ||
      '保存失败，请检查图片大小或重新登录。';
  } catch {error.textContent = '网络连接失败，内容已保留，请重试。';}
  finally {busy=false; update(); submit.textContent=submitLabel;}
};
