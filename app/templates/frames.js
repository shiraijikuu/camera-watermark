/*
 * Camera-WaterMark 内置画框模板数据（FRAME_CATS / FRAMES）
 *
 * 许可证：MIT License。本目录（templates/）内的自有模板数据与模板规范单独以 MIT 授权，
 * 完整文本见同目录 LICENSE，授权范围见仓库根目录 LICENSE-SCOPE.md。
 * 注意：画框渲染、几何计算、装饰绘制等函数仍属于 PolyForm Noncommercial 1.0.0 核心代码，
 * 本文件只包含声明式模板参数，不包含渲染实现。
 */
const FRAME_CATS=[['bar','经典底栏'],['letter','电影黑边'],['brand','品牌风'],['film','胶片相纸'],['pro','专业流行']];
// inset: 照片外留白占整画布比例 t/b/l/r；dark=深底（浅字）；mat=照片衬底色
const FRAMES=[
 // ---- 经典底栏 ----
 {id:'classic',cat:'bar',zh:'经典底栏',en:'Classic bar',bg:'#ffffff',inset:{t:.035,b:.15,l:.035,r:.035},bar:{place:'center'},tc:'#1a1a1a',sc:'#8a8a8a',photo:{shadow:true}},
 {id:'magazine',cat:'bar',zh:'杂志双栏',en:'Magazine',bg:'#ffffff',inset:{t:.02,b:.11,l:.02,r:.02},bar:{place:'split'},tc:'#1f2937',sc:'#9aa0a8',photo:{}},
 {id:'minwhite',cat:'bar',zh:'纯白留白',en:'Minimal white',bg:'#ffffff',inset:{t:.06,b:.135,l:.06,r:.06},bar:{place:'center'},tc:'#9a9a9a',sc:'#c0c0c0',photo:{}},
 {id:'minimal',cat:'bar',zh:'极简角标',en:'Minimal corner',bg:'#ffffff',inset:{t:.015,b:.055,l:.015,r:.015},bar:{place:'corner'},tc:'#555555',sc:'#8a8a8a',photo:{}},
 // ---- 电影黑边 ----
 {id:'cinematic',cat:'letter',zh:'电影黑边',en:'Cinematic',bg:'#000000',dark:true,inset:{t:.09,b:.13,l:0,r:0},bar:{place:'split'},tc:'#f5f5f5',sc:'#b9b9b9',photo:{}},
 {id:'scope',cat:'letter',zh:'宽银幕 2.35:1',en:'CinemaScope',bg:'#000000',dark:true,contentRatio:2.35,inset:{t:.12,b:.14,l:0,r:0},bar:{place:'split'},tc:'#f5f5f5',sc:'#b9b9b9',photo:{}},
 {id:'pureblack',cat:'letter',zh:'纯黑极简',en:'Black minimal',bg:'#0a0a0a',dark:true,inset:{t:.04,b:.135,l:.04,r:.04},bar:{place:'center'},tc:'#ececec',sc:'#9a9a9a',photo:{}},
 // ---- 品牌风 ----
 {id:'leica',cat:'brand',zh:'徕卡风',en:'Leica',bg:'#ffffff',inset:{t:.045,b:.13,l:.03,r:.03},bar:{place:'split'},accent:'#e20612',decor:['leicaLine'],tc:'#1a1a1a',sc:'#7d7d7d',photo:{}},
 {id:'fuji',cat:'brand',zh:'富士经典',en:'Fujifilm',bg:'#f4f1e8',inset:{t:.03,b:.13,l:.03,r:.03},bar:{place:'split'},accent:'#0b7a3b',decor:['filmTag'],tc:'#1d1d1d',sc:'#7a7a72',photo:{}},
 {id:'hasselblad',cat:'brand',zh:'哈苏',en:'Hasselblad',bg:'#0a0a0a',dark:true,inset:{t:.03,b:.135,l:.03,r:.03},bar:{place:'center'},accent:'#e08214',tc:'#f0ece4',sc:'#b9ac97',photo:{}},
 // ---- 胶片相纸 ----
 {id:'polaroid',cat:'film',zh:'拍立得',en:'Polaroid',bg:'#ffffff',inset:{t:.045,b:.20,l:.045,r:.045},bar:{place:'center'},tc:'#333333',sc:'#9a9a9a',photo:{shadow:true}},
 {id:'vintage',cat:'film',zh:'复古胶片',en:'Vintage',bg:'#e9dcc0',inset:{t:.045,b:.14,l:.045,r:.045},bar:{place:'center'},tc:'#6b5a38',sc:'#97855f',photo:{shadow:true}},
 {id:'pastel',cat:'film',zh:'马卡龙粉',en:'Pastel',bg:'#f6d9e3',inset:{t:.05,b:.14,l:.05,r:.05},bar:{place:'center'},tc:'#8a5a6b',sc:'#b08494',photo:{round:.04,shadow:true}},
 {id:'album',cat:'film',zh:'旧相册',en:'Photo album',bg:'#ede2cc',inset:{t:.045,b:.045,l:.03,r:.03},bar:{place:'none'},mat:{color:'#fdfaf2',out:.012},decor:['cornerTri'],tc:'#5a4a32',sc:'#9c8b66',photo:{}},
 {id:'filmstrip',cat:'film',zh:'胶片齿孔',en:'Film strip',bg:'#0a0a0a',dark:true,inset:{t:.04,b:.04,l:.035,r:.035},bar:{place:'none'},decor:['sprocketLR'],tc:'#eeeeee',sc:'#a8a8a8',photo:{}},
 {id:'contact',cat:'film',zh:'接触印样',en:'Contact sheet',bg:'#0a0a0a',dark:true,inset:{t:.06,b:.06,l:.04,r:.04},bar:{place:'none'},mat:{color:'#ffffff',out:.006},decor:['sprocketTB'],tc:'#f5f5f5',sc:'#bdbdbd',photo:{}},
 {id:'darkroom',cat:'film',zh:'暗房样片',en:'Darkroom proof',bg:'#0d0d0d',dark:true,inset:{t:.05,b:.05,l:.05,r:.05},bar:{place:'none'},mat:{color:'#f5efe1',out:.04},decor:['proofStamp'],tc:'#e8e0cf',sc:'#a99e88',photo:{}},
 // ---- 专业/流行 ----
 {id:'cropmarks',cat:'pro',zh:'印刷标记',en:'Crop marks',bg:'#ffffff',inset:{t:.07,b:.12,l:.07,r:.07},bar:{place:'split'},cmyk:true,decor:['cropL'],tc:'#404040',sc:'#8a8a8a',photo:{}},
 {id:'frosted',cat:'pro',zh:'磨砂玻璃',en:'Frosted',bg:'blur',dark:true,inset:{t:.04,b:.14,l:.04,r:.04},bar:{place:'center',chip:true},tc:'#ffffff',sc:'#e6e6e6',photo:{round:.05,shadow:true}},
 {id:'datestamp',cat:'pro',zh:'日期纪念',en:'Date stamp',bg:'#ffffff',inset:{t:.045,b:.16,l:.045,r:.045},bar:{place:'center'},dateAccent:'#d9772b',tc:'#222222',sc:'#b5b5b5',photo:{shadow:true}}
];

if (typeof globalThis !== 'undefined') {
  globalThis.CWM_FRAME_TEMPLATE_DATA = { FRAME_CATS, FRAMES };
}
