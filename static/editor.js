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
  $('#tags').hidden=!dish.value.trim();
  slider.value = score.value;
  slider.style.setProperty('--pct', Number(slider.value)*10 + '%');
  for (const btn of editor.querySelectorAll('[data-vote]'))
    btn.setAttribute('aria-pressed', String(vote.value === btn.dataset.vote));
  $('#hint').textContent = current.value ? '已载入你的原评价，保存后将更新。' :
    (dish.value.trim() ? '这条评价将计入菜品评分。' : '餐厅评分优先于菜品均分');
}
if (rating) {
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
    img.src = item.id ? '/photo/' + item.id + '/thumb/' : item.url;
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
  const record = Object.hasOwn(entries,next[1]) ? entries[next[1]] : null;
  if (current.value || record?.pk) {
    current.value = record?.pk || '';
    editor.elements.icon.value = record?.icon || '';
    score.value = record?.score || '7.0';
    editor.elements.tags.value = (record?.tags || []).join(' ');
    comment.value = record?.comment || '';
    vote.value = record?.vote || '';
    images.filter(i => i.url).forEach(i => URL.revokeObjectURL(i.url));
    images = (record?.photos || []).map(id => ({id}));
    removed = []; renderPhotos();
  }
  sync();
}

async function refresh() {
  const id = ++serial;
  loading = true; update();
  const name = shopKey();
  try {
    const matched = shops.some(o => o.dataset.id === name);
    const data = matched ? await (await fetch('/options/?shop_id='+encodeURIComponent(name))).json()
      : {existing:{},dishes:[]};
    if (serial !== id) return;
    entries = data.existing;
    $('#dishes').replaceChildren(...data.dishes.map(label => new Option(label,label)));
    loadTarget();
    error.textContent = '';
  } catch {
    error.textContent = '读取原评价失败，请刷新重试。';
  } finally {
    if (serial === id) {loading = false; update();}
  }
}
if (rating && !editor.dataset.locked) {
  $('#kinds').onchange=()=>{dish.value=''; refresh();};
  restaurant.oninput = () => {editor.elements.shop_id.value = ''; dish.value = ''; refresh();};
  dish.oninput = () => {if (!loading) loadTarget();};
  refresh();
}
renderPhotos(); sync();

async function resize(file) {
  if (file.size < 450000 || !window.createImageBitmap) return file;
  let bmp;
  try {
    bmp = await createImageBitmap(file, {imageOrientation:'from-image'});
    const ratio = Math.min(1, 1920/Math.max(bmp.width,bmp.height));
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(bmp.width*ratio));
    canvas.height = Math.max(1, Math.round(bmp.height*ratio));
    canvas.getContext('2d').drawImage(bmp,0,0,canvas.width,canvas.height);
    const blob = await new Promise(resolve => canvas.toBlob(resolve,'image/webp',0.9));
    return blob && blob.size < file.size ? blob : file;
  } catch {return file;}
  finally {bmp?.close();}
}

picker.onchange = async () => {
  const files = [...picker.files];
  picker.value = '';
  if (images.length + files.length > 3) {error.textContent = '每条最多放 3 张图片。'; return;}
  error.textContent = ''; busy = true; update();
  const target = selected;
  picker.disabled = true;
  $('#upload-hint').textContent = '正在压缩图片…';
  try {
    for (const file of files) {
      if (file.size > 20*1024*1024) {error.textContent = '单张图片不能超过 20 MB。'; continue;}
      const compressed = await resize(file);
      if (target !== selected) break;
      images.push({file:compressed,url:URL.createObjectURL(compressed)});
      renderPhotos();
    }
  } finally {
    picker.disabled = false; busy = false; update();
    $('#upload-hint').textContent = '';
  }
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
