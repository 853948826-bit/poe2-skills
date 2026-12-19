// Run the pinned LSTM engine without network calls or a shared language cache.
'use strict'
const fs = require('node:fs')
const path = require('node:path')
const {gunzipSync} = require('node:zlib')

async function recognize() {
  const core = await require('./engine.js')({printErr:()=>{}})
  for (const lang of ['chi_sim','eng']) {
    const name = lang+'.traineddata'
    core.FS.writeFile('/'+name,gunzipSync(fs.readFileSync(path.join(__dirname,name+'.gz'))))
  }
  const api = new core.TessBaseAPI()
  if (api.Init(null,'chi_sim+eng',1,null)) throw Error('OCR languages')
  api.SetVariable('tessedit_pageseg_mode','6')
  core.FS.writeFile('/input',fs.readFileSync(0))
  if (api.SetImageFile(1,0) || api.Recognize(null)) throw Error('OCR image')
  process.stdout.write(api.GetTSVText(0))
  api.End()
}
recognize().catch(()=>{process.exitCode=1})
