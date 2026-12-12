import { readFile, writeFile } from "node:fs/promises";
import { randomBytes } from "node:crypto";
const source=process.argv[2]?.replaceAll("\\","/");
const example=await readFile(".env.example","utf8");
const values=example
  .replace(/^BETTER_AUTH_SECRET=$/m,"BETTER_AUTH_SECRET="+randomBytes(36).toString("hex"))
  .replace(/^PROCUREIQ_DEMO_PASSWORD=$/m,"PROCUREIQ_DEMO_PASSWORD="+randomBytes(18).toString("hex"))
  .replace(/^PROCUREIQ_DEMO_PROCUREMENT_PASSWORD=$/m,"PROCUREIQ_DEMO_PROCUREMENT_PASSWORD="+randomBytes(18).toString("hex"))
  .replace(/^PROCUREIQ_SOURCE_DIR=$/m,()=>source?"PROCUREIQ_SOURCE_DIR="+JSON.stringify(source):"PROCUREIQ_SOURCE_DIR=");
try{
  await writeFile(".env",values,{flag:"wx"});
  console.log("Created .env with separate vendor and procurement demo passwords.");
}catch(error){
  if(error.code==="EEXIST")console.log(".env already exists. Edit the local file to update settings.");
  else throw error;
}
