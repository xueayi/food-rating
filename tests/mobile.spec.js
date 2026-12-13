const {test,expect} = require('@playwright/test');
const {mkdtempSync, rmSync} = require('node:fs');
const {tmpdir} = require('node:os');
const {join} = require('node:path');
const {spawn,execFileSync} = require('node:child_process');

const address = '127.0.0.1:' + (20000 + process.pid % 30000);
const baseURL = 'http://' + address;
let temp, server;
test.use({baseURL, viewport:{width:390,height:844},hasTouch:true});
test.beforeAll(async () => {
  temp=mkdtempSync(join(tmpdir(),'food-test-'));
  const env={...process.env,DATA_DIR:temp,INVITE_CODE:'friends',HTTPS:'0',SECRET_KEY:'test-local',ALLOWED_HOSTS:'127.0.0.1',DEBUG:'1'};
  execFileSync('.venv/bin/python',['manage.py','migrate','--noinput'],{env});
  server=spawn('.venv/bin/python',['manage.py','runserver',address,'--noreload'],{env,stdio:['ignore','ignore','inherit']});
  await expect.poll(async()=>{try{return (await fetch(baseURL+'/login/')).status;}catch{return 0;}},{timeout:12000}).toBe(200);
});
test.afterAll(()=>{
  server?.kill();
  if(temp) rmSync(temp,{recursive:true,force:true});
});

async function register(page, name) {
  const password=require('node:crypto').randomUUID();
  await page.goto('/register/');
  await page.fill('#id_username',name);
  await page.fill('#id_password1',password);
  await page.fill('#id_password2',password);
  await page.fill('#id_invite','friends');
  await page.click('.primary');
  await expect(page.locator('.fab')).toBeVisible();
}
test('手机评价、切换打分人、改分和图片', async({page}) => {
  const errors=[];
  page.on('pageerror', e=>errors.push(e.message));
  await register(page,'小李');
  await page.click('.fab');
  await page.fill('[name=restaurant]','小馆');
  await page.fill('[name=dish]','水煮鱼');
  await page.click('[data-point="9"]');
  await page.click('[data-vote=up]');
  await page.fill('textarea','好吃');
  const image=await page.screenshot({type:'png'});
  await expect(page.locator('input[type=file]')).toHaveCount(1);
  await expect(page.locator('input[capture]')).toHaveCount(0);
  await expect(page.getByLabel('添加图片')).toHaveAttribute('accept','image/*');
  await page.locator('label[title="鱼"]').click();
  await page.setInputFiles('input[multiple]',{name:'pic.png',mimeType:'image/png',buffer:image});
  await expect(page.locator('#previews img')).toHaveCount(1);
  await page.click('.primary');
  await expect(page.locator('.intro .score')).toHaveText('9.0');
  await page.click('.review [data-photo]');
  await expect(page.locator('#lightbox img')).toBeVisible();
  await page.click('#lightbox .close');
  await page.click('.fab');
  await page.click('[data-point="0"]');
  await page.click('[data-vote=down]');
  await page.click('.primary');
  await expect(page.locator('.intro .score')).toHaveText('0.0');
  await page.click('.fab');
  await expect(page.locator('#score')).toHaveValue('0.0');
  await page.fill('[name=dish]','水煮鱼');
  await expect(page.locator('textarea')).toHaveValue('好吃');
  await expect(page.locator('#previews img')).toHaveCount(1);
  await page.click('#previews button');
  await expect(page.locator('[name=icon][value=fish]')).toBeChecked();
  await page.click('[data-point="8"]');
  await page.click('.primary');
  await expect(page.locator('.card .score')).toHaveText('8.0');
  await expect(page.locator('.review img')).toHaveCount(0);
  await page.goto('/');
  await page.selectOption('[name=vote]','down');
  await expect(page.locator('.card')).toHaveCount(1);
  await page.selectOption('[name=kind]','nearby');
  await expect(page.locator('.card')).toHaveCount(0);
  await page.selectOption('[name=kind]','company');
  await expect(page.locator('.card')).toHaveCount(1);
  await page.click('[data-tab=timeline]');
  await expect(page.locator('.activity')).toHaveCount(2);
  await page.click('.fab');
  await page.click('a[href="/new/?mode=post"]');
  await expect(page.locator('#score')).toHaveCount(0);
  await page.fill('textarea','午后散步');
  await page.fill('[name=tags]','小吃 下午茶');
  await page.fill('[name=location]','公园');
  await page.locator('label[title="鱼"]').click();
  await page.setInputFiles('input[multiple]',{name:'pic.png',mimeType:'image/png',buffer:image});
  await page.click('.primary');
  await expect(page.locator('.activity')).toHaveCount(3);
  await expect(page.locator('.activity').first()).toContainText('午后散步');
  await page.click('.activity [data-photo]');
  await expect(page.locator('#lightbox img')).toBeVisible();
  await page.click('#lightbox .close');
  await page.click('[data-tab=shop]');
  await expect(page.locator('.card')).toHaveCount(1);
  await page.click('.account');
  await page.getByText('退出登录').click();
  await register(page,'小王');
  await page.click('#choose');
  await page.fill('#people input','小李');
  await page.getByRole('button',{name:'小李'}).click();
  await expect(page.locator('#choose')).toHaveText('小李');
  await page.reload();
  await expect(page.locator('#choose')).toHaveText('小李');
  await page.click('.card');
  await expect(page.getByText('编辑',{exact:true})).toHaveCount(0);
  await page.click('.fab');
  await page.click('[data-point="6"]');
  await page.click('.primary');
  await expect(page.locator('.intro .score')).toHaveText('6.0');
  await page.click('#choose');
  await page.click('[data-person=""]');
  await expect(page.locator('.intro .score')).toHaveText('3.0');
  expect(errors).toEqual([]);
});

test('筛选图标对齐，同名店按类型区分', async({page})=>{
  await register(page,'小白');
  for (const width of [320,390,1280]) {
    await page.setViewportSize({width,height:844});
    await expect(page.locator('.site-footer')).toContainText(/食记 v\d+\.\d+\.\d+/);
    await expect(page.locator('.site-footer a')).toHaveAttribute('href','https://github.com/xueayi/food-rating');
    await expect(page.locator('.account svg')).toHaveCount(0);
    const offsets=await page.locator('.tools .pick').evaluateAll(items=>items.map(item=>{
      const icon=item.querySelector('svg').getBoundingClientRect();
      return icon.width ? icon.left-item.getBoundingClientRect().left : -1;
    }));
    expect(offsets).toHaveLength(4);
    expect(offsets[0]).toBeGreaterThan(0);
    expect(new Set(offsets).size).toBe(1);
    expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBe(width);
  }
  await page.setViewportSize({width:390,height:844});
  for (const kind of ['company','nearby']) {
    await page.click('.fab');
    await page.fill('[name=restaurant]','同名店');
    await page.check('[name=kind][value='+kind+']');
    await page.fill('[name=dish]','春卷');
    await page.fill('[name=tags]',kind);
    await page.click('.primary');
    await expect(page.locator('.intro')).toBeVisible();
    await page.goto('/');
  }
  await page.click('.fab');
  await page.fill('[name=restaurant]','同名店 · 周边');
  await expect(page.locator('#kinds')).toBeHidden();
  await page.fill('[name=dish]','春卷');
  await expect(page.locator('[name=tags]')).toHaveValue('nearby');
});
