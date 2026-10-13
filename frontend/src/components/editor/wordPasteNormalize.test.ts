// @vitest-environment jsdom
/**
 * Word/WPS 粘贴语义归一回归：标题（class/mso-outline-level → h1~6）与
 * mso-list 列表段落 → ul/ol 嵌套。两者都必须在 cleanPastedHtml 剥
 * class/mso 样式之前生效，这里同时验证「归一 → 清洗」全链路结构保留。
 */
import { test } from 'vitest'
import assert from 'node:assert/strict'
import { normalizeWordHeadings, normalizeWordLists } from './wordPasteNormalize'
import { cleanPastedHtml } from './pasteClean'

test('normalizeWordHeadings：MsoHeading/标题 class 与 mso-outline-level 三类信号转语义标题', () => {
  const html = ['<p class=MsoHeading1><span>总体要求</span></p>', '<p class=MsoNormal style="mso-outline-level:2"><span>工作原则</span></p>', '<p class=Title1><span>附录</span></p>', '<p class=MsoNormal><span>普通段落不动</span></p>'].join('')
  const out = normalizeWordHeadings(html)
  assert.match(out, /<h1>.*总体要求/)
  assert.match(out, /<h2>.*工作原则/)
  assert.match(out, /<h1>.*附录/) // Title 无数字 → 1 级
  assert.match(out, /<p class="[^"]*MsoNormal[^"]*"><span>普通段落不动/)
  const d2 = new DOMParser().parseFromString(out, 'text/html')
  assert.equal(
    Array.from(d2.querySelectorAll('h1,h2,h3,h4,h5,h6')).some(h => (h.textContent || '').includes('普通段落')),
    false,
    '普通段落不得被升为标题',
  )
})

test('normalizeWordLists：无序符号列表还原 ul>li，marker 字面字符被摘除', () => {
  const html = ['<p class=MsoListParagraph style="mso-list:l0 level1 lfo1"><span style="font-family:Symbol;mso-fareast-font-family:Symbol"><span style="mso-list:Ignore">·</span></span>第一项内容</p>', '<p class=MsoListParagraph style="mso-list:l0 level1 lfo1"><span style="font-family:Symbol"><span style="mso-list:Ignore">·</span></span>第二项内容</p>'].join('')
  const out = normalizeWordLists(html)
  const doc = new DOMParser().parseFromString(out, 'text/html')
  const ul = doc.querySelector('ul')
  assert.ok(ul, '应产出 ul')
  assert.equal(ul.querySelectorAll(':scope > li').length, 2)
  assert.match(ul.textContent || '', /第一项内容/)
  assert.doesNotMatch(ul.textContent || '', /·/, '项目符号字面字符不得残留')
})

test('normalizeWordLists：编号列表还原 ol（marker 文本判型）', () => {
  const html = ['<p style="mso-list:l1 level1 lfo2"><span style="mso-list:Ignore">1.</span>建立台账</p>', '<p style="mso-list:l1 level1 lfo2"><span style="mso-list:Ignore">2.</span>逐项销号</p>'].join('')
  const out = normalizeWordLists(html)
  const doc = new DOMParser().parseFromString(out, 'text/html')
  const ol = doc.querySelector('ol')
  assert.ok(ol, '编号 marker 应判型为 ol')
  assert.equal(ol.querySelectorAll(':scope > li').length, 2)
  assert.doesNotMatch(ol.textContent || '', /^\s*1\./)
})

test('normalizeWordLists：level1/level2 嵌套装配为 li 内子列表', () => {
  const li1 = '<p style="mso-list:l0 level1 lfo1"><span style="mso-list:Ignore">1.</span>上级任务</p>'
  const li2 = '<p style="mso-list:l0 level2 lfo1"><span style="mso-list:Ignore">a.</span>子任务甲</p>'
  const out = normalizeWordLists(li1 + li2)
  const doc = new DOMParser().parseFromString(out, 'text/html')
  const outerOl = doc.querySelector('ol')
  assert.ok(outerOl, '外层为 ol（1. 编号）')
  const inner = outerOl.querySelector('li > ol')
  assert.ok(inner, 'level2 应装配为 li 内子列表')
  assert.match(inner.textContent || '', /子任务甲/)
})

test('normalizeWordLists：同级不同列表组（ul 组后接 ol 组）断开重开，不并入前一列表', () => {
  const html = ['<p style="mso-list:l0 level1 lfo1"><span style="font-family:Symbol"><span style="mso-list:Ignore">·</span></span>符号项</p>', '<p style="mso-list:l1 level1 lfo2"><span style="mso-list:Ignore">1.</span>编号项一</p>', '<p style="mso-list:l1 level1 lfo2"><span style="mso-list:Ignore">2.</span>编号项二</p>'].join('')
  const out = normalizeWordLists(html)
  const doc = new DOMParser().parseFromString(out, 'text/html')
  assert.equal(doc.querySelectorAll('ul').length, 1, 'ul 与 ol 各一')
  assert.equal(doc.querySelectorAll('ol').length, 1, 'ol 独立成列表')
  assert.equal(doc.querySelector('ul')!.textContent, '符号项')
  assert.equal(doc.querySelectorAll('ol > li').length, 2)
})

test('归一→清洗全链路：结构保留、class/mso 信号剥离', () => {
  const html = '<p class=MsoHeading2><span>一、总体要求</span></p>' + '<p class=MsoListParagraph style="mso-list:l0 level1 lfo1"><span style="font-family:Symbol"><span style="mso-list:Ignore">·</span></span>清单事项</p>'
  const out = cleanPastedHtml(normalizeWordHeadings(normalizeWordLists(html)))
  const doc = new DOMParser().parseFromString(out, 'text/html')
  assert.ok(doc.querySelector('h2'), '标题语义在清洗后保留')
  assert.ok(doc.querySelector('ul > li'), '列表结构在清洗后保留')
  assert.equal(doc.querySelector('[class]'), null, 'class 应全剥')
  assert.equal(doc.body.innerHTML.includes('mso-'), false, 'mso 声明应全剥')
})

test('非 Word HTML：normalizeWordLists 原样返回不误伤', () => {
  const html = '<p style="mso-list:none">仅含 mso-list 无 level 声明</p><div>普通块</div>'
  assert.equal(normalizeWordLists(html), html)
})
