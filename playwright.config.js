const {defineConfig}=require('@playwright/test');
module.exports=defineConfig({testDir:'./tests',timeout:45000, use:{channel:process.env.PW_CHANNEL||'chrome'}});
