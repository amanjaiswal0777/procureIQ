import "dotenv/config";
import assert from "node:assert/strict";
import { chromium } from "playwright";
const url = process.env.PROCUREIQ_TEST_URL || "http://127.0.0.1:8000";
const browser = await chromium.launch({ channel: "msedge", headless: true });
try {
 const page=await browser.newPage(); const errors=[];
 page.on('pageerror',error=>{errors.push(error.message); console.error('Browser error:',error.message);});
 await page.goto(url);
 await page.getByRole('link',{name:'Continue to Internal Workspace',exact:true}).click();
 await page.getByLabel('Business email').fill('buyer@procureiq.test');
 await page.getByLabel('Password',{exact:true}).fill(process.env.PROCUREIQ_DEMO_PROCUREMENT_PASSWORD);
 await page.getByRole('button',{name:'Sign in',exact:true}).click();
 await page.getByRole('heading',{name:'RFQ workspace',exact:true}).waitFor();
 const rfq=page.locator('tr').filter({has:page.locator('.badge.awarded')}).locator('a.row-title').first(); const href=await rfq.getAttribute('href');
 for(const tab of ['overview','compare','analysis','decision']) {
   await page.goto(url+href+'?tab='+tab);
   await page.getByRole('heading',{level:1}).waitFor();
   await page.waitForTimeout(300);
   assert.equal(await page.locator('[role="alert"]').count(),0,tab);
 }
 await page.goto(url+'/workspace/assistant');
 await page.getByLabel('Your question').fill('"approval matrix"');
 await page.getByRole('button',{name:'Ask assistant'}).click();
 await page.getByText('MCP evidence lookup',{exact:true}).waitFor();
 await page.goto(url+'/workspace/new');
 await page.getByLabel('Title',{exact:true}).fill('Parcel browser verification');
 await page.getByLabel('Category',{exact:true}).fill('Furniture');
 await page.getByLabel('Delivery location').fill('Delhi');
 await page.getByLabel('Required delivery date').fill('2030-02-01');
 await page.getByLabel('Submission deadline (IST)').fill('2030-01-01T12:00');
 await page.getByLabel('Technical specifications').fill('Adjustable mesh chairs');
 await page.getByLabel('Item description').fill('Mesh chair');
 await page.getByLabel('Quantity',{exact:true}).fill('12');
 await page.getByLabel('Unit',{exact:true}).fill('each');
 await page.getByRole('button',{name:'Save RFQ draft'}).click();
 await page.getByRole('heading',{name:'Parcel browser verification',exact:true}).waitFor();
 assert.deepEqual(errors,[]);
 console.log('Parcel browser checks passed: sign-in, navigation, RFQ tabs, MCP assistant, and RFQ creation.');
} finally { await browser.close(); }
