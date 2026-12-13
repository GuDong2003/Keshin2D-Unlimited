// 中日双语界面词典（默认简体中文，保留原日文，支持一键热切换与 ?lang=zh|ja）
const LANG_KEY = 'keshin2d.ui.lang.v1';

export const EXPR_LABELS = {
  zh: {
    '通常': '默认',
    'にこ': '微笑',
    '笑顔': '大笑',
    'わーい': '开心',
    'にしし': '坏笑',
    'にやり': '得意',
    'ウインク': '眨眼',
    '閉じ目': '闭眼',
    'びっくり': '惊讶',
    'ぽかん': '发呆',
    'ジト目': '死鱼眼',
    '怒り': '生气',
    '困り': '困扰',
    'ω': '猫嘴 ω',
    '照れ': '害羞',
    'てへ': '吐舌',
    '蔑む': '轻蔑',
    '青ざめ': '发青流泪',
    'ハート': '爱心眼',
    'キラキラ': '星星眼',
    'ぐるぐる': '蚊香眼',
    '闇': '黑化',
  },
  ja: {},
};

export const VOWEL_LABELS = {
  zh: { a: '啊', i: '衣', u: '乌', e: '诶', o: '哦' },
  ja: { a: 'あ', i: 'い', u: 'う', e: 'え', o: 'お' },
};

export const DIRS_LABELS = {
  zh: ['左上', '上', '右上', '左', '正面', '右', '左下', '下', '右下'],
  ja: ['左上', '上', '右上', '左', '正面', '右', '左下', '下', '右下'],
};

const DICT = {
  zh: {
    'meta.title': 'Keshin2D Unlimited',
    'ui.modelsel.title': '切换角色模型',
    'ui.lang.btn': '日本語',
    'ui.lang.title': '切换界面语言（中文 / 日本語）',
    'ui.hide': '隐藏 ✕',
    'ui.hide.title': '隐藏控制面板（按 H 键可切换）',
    'ui.show.title': '展开控制面板（按 H 键可切换）',
    'ui.campv.close.title': '关闭追踪预览小窗（可在面板中重新开启「在右下角显示追踪预览」）',

    'tab.play': '互动',
    'tab.actions': '动作',
    'tab.wardrobe': '穿搭',
    'tab.settings': '设置',
    'sec.control': '控制方式',
    'mode.mouse': '鼠标',
    'mode.mouse.title': '视线与头部跟随鼠标移动',
    'mode.camera': '摄像头',
    'mode.camera.title': '使用摄像头实时捕捉面部表情与动作',
    'mode.demo': '自动演示',
    'mode.demo.title': '循环播放角色自动待机表演',

    'cam.track': '追踪项：',
    'cam.track.title': '选择摄像头追踪部位。支持手部骨骼的模型勾选「手部」即可实时驱动双臂与双面五指；身体追踪暂仅用于小窗预览',
    'cam.face': '面部',
    'cam.body': '身体',
    'cam.hand': '手部',
    'cam.mirror': '镜像显示',
    'cam.mirror.title': '开启后你向右转时，画面里的角色也同步向右转',
    'cam.preview': '在右下角显示追踪预览',
    'cam.preview.title': '不会显示摄像头真实画面，仅绘制关键点与连线（蓝=面部、绿=身体、红=手部）',

    'sec.voice': '语音与口型',
    'mic.enable': '麦克风口型同步',
    'mic.meter.title': '当前麦克风音量',

    'sec.expr': '表情',
    'sec.actions': '手部动作与捕捉',
    'actions.stateCard': '手部捕捉状态',
    'actions.camBtn': '开启摄像头手部实时捕捉',
    'actions.camTip': '开启后可直接对着镜头自由比划，自动识别掌心/掌背与五指弯伸；手离开镜头后自动垂回原位。',
    'actions.presets': '快捷手势',
    'actions.side': '选择手：',
    'actions.sideR': '右手(左)',
    'actions.sideL': '左手(右)',
    'actions.sideBoth': '双手',
    'actions.face': '朝向：',
    'actions.faceAuto': '自动',
    'actions.facePalm': '掌心',
    'actions.faceSide': '侧掌',
    'actions.faceBack': '掌背',
    'actions.yaw': '3D 翻掌角度',
    'actions.hold': '保持姿势（取消则 3 秒后自动放松回落）',
    'actions.reset': '复原自然垂手',
    'actions.stIdle': '当前：待机（自然垂手）',
    'actions.stCam': '当前：3D 摄像头实时捕捉中',
    'actions.stHoldLost': '当前：短暂丢手保持中…',
    'actions.stPreset': '当前：3D 快捷手势 · {name}',
    'actions.palmTag': '掌心',
    'actions.sideTag': '侧掌',
    'actions.backTag': '掌背',
    'sec.wardrobe': '换装与鞋袜',
    'wardrobe.sync': '切换服装时同步推荐鞋袜',
    'wardrobe.none': '不穿',
    'wardrobe.req': '{n} 套 · 必选',
    'wardrobe.opt': '{n} 款 · 可脱',
    'wardrobe.cur': '当前：',
    'expr.more': '▸ 更多表情（{n}）',
    'expr.less': '▾ 收起更多表情',
    'expr.keyTip': '也可按数字键 {k} 快捷切换',

    'sec.bg': '背景与画面',
    'bg.room.title': '明亮背景',
    'bg.dark.title': '深色背景',
    'bg.white.title': '纯白背景',
    'bg.green.title': '绿幕（色度抠像）',
    'bg.transparent.title': '透明背景（适合 OBS 浏览器源）',
    'view.hint': '拖动画面可移动位置，滚轮可缩放。',
    'view.reset': '重置画面',

    'sec.prefs': '偏好设置',
    'sec.prefs.sub': '动效强度・转头幅度・口型',
    'sec.author': '创作者设置',
    'sec.author.sub': '精细参数与配置导出',
    'author.hint': '用于调整角色初始默认参数；日常使用无需展开。',
    'author.hair': '显示头发（取消勾选可用于检查脸型）',
    'sec.manual': '手动控制（表情・朝向・口型）',
    'sec.tune': '面部立体与发丝摇晃（高级）',
    'sec.physics': '物理摇晃配件（{n} 项）',
    'sec.eye': '瞳孔动效（果冻・水润）',
    'sec.export': '导出当前参数（作为初始值）',

    'obs.copy': '复制 OBS 专用链接',
    'obs.copy.title': '生成包含当前画面位置、背景、控制方式与偏好设置的专属链接',
    'obs.copied': '已复制。',
    'obs.select': '请手动选中上方链接复制。',
    'obs.tail': '请粘贴到 OBS「浏览器」源的 URL 中，并保持本地服务窗口开启；若重新调整了参数，再次复制替换即可（麦克风音色校准不会写入链接）。',

    'feel.title': '动效手感',
    'feel.calm': '轻柔',
    'feel.normal': '标准',
    'feel.lively': '活泼',
    'feel.preview': '▶ 试动一下',
    'feel.preview.title': '让角色左右摇头并点头，预览摇晃手感（鼠标模式下生效）',
    'feel.note': '100% 为该角色的默认动效强度；调整后会轻微晃动预览效果。',
    'feel.physToggle': '按配件单独调整（{n} 项）',

    'limits.title': '转头幅度上限',
    'limits.note': '点击下方方向按钮可将头部定格在该方向极限位置，方便边看效果边调下方的角度上限。',
    'limits.back': '取消定格',
    'limits.back.title': '恢复定格前的控制方式（如鼠标追随）',

    'tune.reset': '恢复面部与发丝默认参数（含幅度上限）',
    'phys.reset': '恢复摇晃配件默认值',
    'eye.note': '眨眼后瞳孔会有轻微果冻弹动；点击「眨一下眼」可立刻预览，设为 0 则关闭对应效果。',
    'eye.blink': '眨一下眼',
    'eye.reset': '恢复瞳孔动效默认值',

    'vowels.title': '元音口型微调',
    'vowels.note': '点击某个元音可定格该口型，用下方滑块微调发音时的最大张口形态；再次点击取消定格。',
    'vowels.resetOne': '恢复「{v}」默认值',

    'lip.title': '麦克风口型校准',
    'lip.gain': '口型灵敏度',
    'lip.gate': '忽略微小杂音',
    'lip.scale': '音调适配',
    'lip.note': '如果口型和发音不够贴合，点击「校准我的声音」，按提示依次拉长发出「啊—」「衣—」等音即可。',
    'lip.calPrefix': '已校准元音：',
    'lip.calNone': '未校准（使用通用预设 ×「音调适配」）',
    'lip.noMic': '无法启用麦克风，请检查浏览器的麦克风权限。',
    'lip.prompt': '{retry}请拉长发出「{v}—」的声音…{cnt}',
    'lip.retry': '未听清，请再试一次：',
    'lip.fail': '未能识别「{v}」，请在安静环境中重试。',
    'lip.wiz': '校准我的声音',
    'lip.wiz.title': '依次录制 5 个元音各 1 秒，适配你的声线',
    'lip.relearn': '单独重录：',
    'lip.relearnOne': '仅重新录制「{v}」',
    'lip.forget': '清除校准',
    'lip.talkDemo': '口型演示',
    'lip.talkDemo.title': '按台词元音循环演示口型动画（无声音），再次点击停止',
    'lip.aiueo': '演示五个元音',
    'lip.aiueo.title': '依次演示 a·i·u·e·o 五个元音口型各 2 遍（无声音）',

    'prefs.resetAll': '全部偏好恢复默认',
    'prefs.resetAll.title': '将动效手感、转头上限、麦克风设置和元音口型恢复为该角色初始值（保留已校准音色）',

    'export.btn': '导出当前参数 JSON',
    'export.copied': '已复制。',
    'export.select': '请选中下方文本手动复制。',
    'export.note': '可将 JSON 中对应的 tune / params / hat / physics_tune / keyMouthShapes / eyeTune 填入 char.json 作为初始值（「动效手感」百分比属于个人偏好，不会写入）。',

    'status.mouse': '角色会跟随鼠标光标移动',
    'status.demo': '自动表演循环播放中（无声音）',
    'status.manual': '已定格当前朝向/表情（点击上方控制方式可恢复）',
    'status.loading': '正在加载角色贴图…',
    'status.noKey': '该模型缺少眼口关键帧（keyEye / keyMouth），无法打开。',
    'status.noWebGL': '当前浏览器不支持 WebGL2',
    'status.camReady': '摄像头面捕运行中',
    'status.camPrep': '正在启动摄像头与追踪模型…',
    'status.camFail': '无法启动摄像头：{err}',
    'status.trkFail': '无法启动{kind}追踪：{err}',
    'status.micFail': '无法启动麦克风：{err}',
    'status.pvFps': '{fps} FPS · 耗时 {ms} ms',
    'status.pvNone': '未勾选任何追踪项',
    'status.pvNoFace': '未检测到人脸',
    'status.pvBodyLoad': '正在加载身体追踪…',
    'status.pvNoBody': '未检测到身体',
    'status.pvHandLoad': '正在加载手部追踪…',
    'status.pvNoHand': '未检测到手部',

    // PARAMS
    'p.yaw': '头部左右',
    'p.pitch': '头部上下',
    'p.roll': '头部歪斜',
    'p.bodyX': '身体左右',
    'p.eyeR': '右眼（画面左）',
    'p.eyeL': '左眼（画面右）',
    'p.eyeSmile': '笑眼程度',
    'p.gazeX': '视线左右',
    'p.gazeY': '视线上下',
    'p.browY': '眉毛上下',
    'p.browAngle': '眉毛角度',
    'p.browShow': '眉毛透发强度',
    'p.eyeTilt': '眼型倾斜（困−/怒+）',
    'p.eyeJito': '死鱼眼',
    'p.eyeShut': '紧闭双眼',
    'p.irisSize': '瞳孔大小',
    'p.cheek': '脸颊红晕',
    'p.browForm': '眉形弧度',
    'p.mouthOpen': '张口幅度',
    'p.mouthForm': '嘴角弧度',
    'p.mouthWidth': '嘴巴宽度',
    'p.mouthWave': '波浪嘴',
    'p.mouthTongue': '伸舌头',

    // TUNE
    't.yawMax': '左右转头上限 (°)',
    't.upMax': '抬头上限 (°)',
    't.downMax': '低头上限 (°)',
    't.rollMax': '歪头上限 (°)',
    't.depth': '面部立体深度',
    't.sway': '头发摇晃幅度',
    't.solid': '鼻口立体视差',
    't.faceFit': '抬头/低头时鼻口跟随眼睛',
    't.mouthFit': '侧头时保持嘴型不畸变',
    't.mouthDownSize': '低头时自然缩小嘴部',
    't.mouthPitchBend': '随俯仰弧度弯曲嘴型',
    't.eyeFit': '侧头时眉眼对齐下巴中心',
    't.headTilt': '斜视时脸部中轴自然倾斜',
    't.faceDown': '低头时脸颊轮廓随眼睛下沉',
    't.turn': '转头发丝惯性飘动',
    't.strand': '左右发束摇晃差异',
    't.fluff': '发束蓬松弹性',
    't.exprLive': '表情切换弹性过渡',
    't.link': '眉眼下睑自然联动',
    't.browBounce': '眨眼时眉毛微弹',
    't.bodyMove': '身体呼吸与惯性晃动',
    't.bodyTurn': '转头时带动身体微转',
    't.legSway': '全身脚步重心微晃',
    't.lash': '侧头时远侧睫毛透出轮廓',

    // EYE_TUNE / USER_ITEMS / KM_SHAPE / PHYS
    'et.puru': '瞳孔果冻弹动',
    'et.lens': '瞳孔内部缩放感',
    'et.shimmer': '眼神水润微颤',
    'et.gazeBounce': '视线切换回弹',
    'u.sway': '头发与配件摇晃',
    'u.body': '身体呼吸与晃动',
    'u.puru': '瞳孔果冻弹动',
    'km.open': '张开倍率',
    'km.width': '宽度倍率',
    'km.y': '上下偏移',
    'ph.gain': '摆动幅度',
    'ph.k': '回弹速度',
    'ph.c': '阻尼稳定',
  },

  ja: {
    'meta.title': 'Keshin2D Unlimited',
    'ui.modelsel.title': 'モデルを切り替えます',
    'ui.lang.btn': '中文',
    'ui.lang.title': '表示言語を切り替え（中文 / 日本語）',
    'ui.hide': '隠す ✕',
    'ui.hide.title': 'パネルを隠す（H キーでも切り替え）',
    'ui.show.title': 'パネルを出す（H キーでも切り替え）',
    'ui.campv.close.title': 'この確認の表示を消す（パネルの「カメラの確認を右下に出す」で、また出せます）',

    'tab.play': '操作',
    'tab.actions': 'アクション',
    'tab.wardrobe': '着せ替え',
    'tab.settings': '設定',
    'sec.control': '動かし方',
    'mode.mouse': 'マウス',
    'mode.mouse.title': 'カーソルの方を向きます',
    'mode.camera': 'カメラ',
    'mode.camera.title': 'Web カメラで、顔の動きに合わせます',
    'mode.demo': 'おまかせ',
    'mode.demo.title': 'ひとり芝居を、くり返し再生します',

    'cam.track': 'トラッキング：',
    'cam.track.title': 'カメラで読み取る物。手リグ対応モデルでは「手」を入れると両腕と両面5指がリアルタイム追従します（体は確認小窓のみ）',
    'cam.face': '顔',
    'cam.body': '体',
    'cam.hand': '手',
    'cam.mirror': '鏡映し',
    'cam.mirror.title': '自分が右を向くと、画面でも右を向きます',
    'cam.preview': 'カメラの確認を右下に出す',
    'cam.preview.title': 'カメラの映像そのものは出しません。読み取った点と線だけを描きます（顔は青・体は緑・手は赤）。小窓の ✕ でも消せます',

    'sec.voice': '声と口',
    'mic.enable': 'マイクで口パク',
    'mic.meter.title': 'マイクの音の大きさ',

    'sec.expr': '表情',
    'sec.actions': 'ハンドアクション',
    'actions.stateCard': 'ハンドトラッキング状態',
    'actions.camBtn': 'カメラの手トラッキングを開始',
    'actions.camTip': 'カメラに向かって自由に手を動かすと、手のひら・手の甲と5本指がそのまま追従します。',
    'actions.presets': 'クイックジェスチャー',
    'actions.side': '使う手：',
    'actions.sideR': '右手(左)',
    'actions.sideL': '左手(右)',
    'actions.sideBoth': '両手',
    'actions.face': '向き：',
    'actions.faceAuto': '自動',
    'actions.facePalm': '手のひら',
    'actions.faceSide': '横向き',
    'actions.faceBack': '手の甲',
    'actions.yaw': '3D 手首ひねり',
    'actions.hold': 'ポーズを保持（オフで3秒後に戻す）',
    'actions.reset': '自然な垂れ手に戻す',
    'actions.stIdle': '現在：待機中（自然な垂れ手）',
    'actions.stCam': '現在：3D カメラ手追従中',
    'actions.stHoldLost': '現在：見失い保持中…',
    'actions.stPreset': '現在：3D クイック姿勢 · {name}',
    'actions.palmTag': '手のひら',
    'actions.sideTag': '横向き',
    'actions.backTag': '手の甲',
    'sec.wardrobe': '着せ替え・靴下・靴',
    'wardrobe.sync': '衣装に合わせて推奨の靴下・靴に変更',
    'wardrobe.none': 'なし',
    'wardrobe.req': '{n} 種・必須',
    'wardrobe.opt': '{n} 種・着脱可',
    'wardrobe.cur': '現在：',
    'expr.more': '▸ ほかの表情（{n}）',
    'expr.less': '▾ ほかの表情を閉じる',
    'expr.keyTip': '数字キー {k} でも切り替え',

    'sec.bg': '背景と配置',
    'bg.room.title': '明るい色',
    'bg.dark.title': '暗い色',
    'bg.white.title': '白',
    'bg.green.title': '緑（クロマキー）',
    'bg.transparent.title': '透過（OBS のブラウザソース用）',
    'view.hint': '画面をドラッグで位置、ホイールで大きさ。',
    'view.reset': '配置を戻す',

    'sec.prefs': '好みに合わせる',
    'sec.prefs.sub': '動き・向きの上限・口',
    'sec.author': 'キャラを作る人向け',
    'sec.author.sub': '細かい値と書き出し',
    'author.hint': 'キャラの初期値を決めるための項目です。ふだん使うだけなら、開かなくてかまいません。',
    'author.hair': '髪を表示（外すと、顔の確認用）',
    'sec.manual': '手で動かす（表情・向き・口）',
    'sec.tune': '顔の動き・髪の揺れ（くわしく）',
    'sec.physics': '揺れ物（{n} 個）',
    'sec.eye': '瞳の動き（ぷるん・うるみ）',
    'sec.export': '今の調整値を書き出す（初期値にする）',

    'obs.copy': 'OBS 用の URL をコピー',
    'obs.copy.title': '今の配置・背景・動かし方・好みの値を入れた URL を作ります',
    'obs.copied': 'コピーしました。',
    'obs.select': '上の文字を選んでコピーしてください。',
    'obs.tail': 'OBS の「ブラウザ」ソースの URL に貼ってください。起動した黒い窓（サーバー）は、開いたままにします。調整を変えたら、もう一度コピーして貼り直します（マイクの声の覚えは、URL には入りません）。',

    'feel.title': '動きの好み',
    'feel.calm': 'おちついた',
    'feel.normal': 'ふつう',
    'feel.lively': '元気',
    'feel.preview': '▶ ためしに動かす',
    'feel.preview.title': '顔を左右に振って、うなずきます（揺れ方の違いを見るため。動かし方が「マウス」のとき）',
    'feel.note': '100% が、このキャラの初期の動きです。値を変えると、ためしに顔を振って見せます（揺れ方の違いは、動いたときに見えます）。',
    'feel.physToggle': '飾りごとに決める（{n} 個）',

    'limits.title': '向きの上限',
    'limits.note': '向きのボタンを押すと、その向きの上限いっぱいで顔が止まります。止めたまま、下の上限を動かして、崩れない所・好みの所に決めてください。',
    'limits.back': '止めるのをやめる',
    'limits.back.title': '向きを止める前の動かし方（マウスなど）へ戻します',

    'tune.reset': '顔の動き・髪の揺れを初期値に戻す（向きの上限も）',
    'phys.reset': '揺れ物を初期値に戻す',
    'eye.note': 'まばたきのあと、瞳がぷるんと揺れます。「まばたきさせる」を押すと、すぐに見られます。0 にすると、その動きは無くなります。',
    'eye.blink': 'まばたきさせる',
    'eye.reset': '瞳の動きを初期値に戻す',

    'vowels.title': '母音の口の大きさ',
    'vowels.note': '母音を押すと、その口の形で止まります。下のスライダーで、声を出したときの、いちばん大きく開いた形を決めてください。もう一度押すと、止めるのをやめます。',
    'vowels.resetOne': '「{v}」を初期値に戻す',

    'lip.title': 'マイクの口パク',
    'lip.gain': '口パクの大きさ',
    'lip.gate': '小さい音を無視',
    'lip.scale': '声の高さ',
    'lip.note': '口の形が声と合わないときは、「声を覚えさせる」を押して、案内のとおりに「あー」「いー」…と 1 つずつ、のばして言ってください。',
    'lip.calPrefix': '覚えた声: ',
    'lip.calNone': 'なし（一般的な値 ×「声の高さ」を使っています）',
    'lip.noMic': 'マイクを使えませんでした。ブラウザの、マイクの許可を確かめてください。',
    'lip.prompt': '{retry}「{v}ー」と、のばして言ってください…{cnt}',
    'lip.retry': '聞き取れませんでした。もう一度、',
    'lip.fail': '「{v}」が聞き取れませんでした。静かな所で、もう一度押してください。',
    'lip.wiz': '声を覚えさせる',
    'lip.wiz.title': '「あ」から「お」まで、順に 1 秒ずつ、あなたの声を覚えます',
    'lip.relearn': '1 つだけ覚え直す:',
    'lip.relearnOne': '「{v}」だけ、覚え直す',
    'lip.forget': '忘れる',
    'lip.talkDemo': '口パクデモ',
    'lip.talkDemo.title': 'せりふの母音どおりに口を動かします（音は出ません）。もう一度押すと止まります',
    'lip.aiueo': 'あいうえお と言わせる',
    'lip.aiueo.title': '「あ・い・う・え・お」を順に 2 回言わせます（音は出ません）',

    'prefs.resetAll': '好みを全部もとに戻す',
    'prefs.resetAll.title': '動きの好み・向きの上限・マイクの口パク・母音の口の大きさを、このキャラの初期値に戻します（覚えた声は、消しません）',

    'export.btn': '今の調整値を書き出す',
    'export.copied': 'コピーしました。',
    'export.select': '下の文字を選んでコピーしてください。',
    'export.note': 'char.json の同じ名前の項目（tune・params・hat・physics_tune・keyMouthShapes・eyeTune）と置き換えて、モデルを書き出し直すと初期値になります。口の形・口の幅は、「手で動かす」で動かしているときは、そのスライダーの今の値、それ以外のときは、今の初期値です。「動きの好み」の % は、使う人の好みなので、入りません。',

    'status.mouse': 'マウスカーソルの方を向きます',
    'status.demo': 'ひとり芝居を、くり返し再生します（声は出ません）',
    'status.manual': '向きや表情を、手で止めています（上の「動かし方」を押すと、戻ります）',
    'status.loading': '画像を読み込み中…',
    'status.noKey': 'このモデルは、目と口のキーの形（keyEye・keyMouth）が無いので、開けません。Keshin2D Unlimited の道具（partsgen/tools/pipeline.py model）で書き出し直してください',
    'status.noWebGL': 'WebGL2 が使えません',
    'status.camReady': 'カメラで追従中',
    'status.camPrep': 'カメラとモデルを準備中…',
    'status.camFail': 'カメラを開始できませんでした: {err}',
    'status.trkFail': '{kind}の読み取りを開始できませんでした: {err}',
    'status.micFail': 'マイクを開始できませんでした: {err}',
    'status.pvFps': '{fps} FPS・読み取り {ms} ms',
    'status.pvNone': 'トラッキングが選ばれていません',
    'status.pvNoFace': '顔が見つかりません',
    'status.pvBodyLoad': '体を準備中…',
    'status.pvNoBody': '体が見つかりません',
    'status.pvHandLoad': '手を準備中…',
    'status.pvNoHand': '手が見つかりません',

    'p.yaw': '顔の左右',
    'p.pitch': '顔の上下',
    'p.roll': '顔のかしげ',
    'p.bodyX': '体の左右',
    'p.eyeR': '右目（画面左）',
    'p.eyeL': '左目（画面右）',
    'p.eyeSmile': '笑い目',
    'p.gazeX': '視線 左右',
    'p.gazeY': '視線 上下',
    'p.browY': '眉の上下',
    'p.browAngle': '眉の角度',
    'p.browShow': '眉を髪の上に',
    'p.eyeTilt': '目の傾き（困り − / にらみ +）',
    'p.eyeJito': 'ジト目',
    'p.eyeShut': 'ぎゅっと閉じる',
    'p.irisSize': '瞳の大きさ',
    'p.cheek': 'ほほの赤み',
    'p.browForm': '眉の形（山なり +）',
    'p.mouthOpen': '口の開き',
    'p.mouthForm': '口の形',
    'p.mouthWidth': '口の幅',
    'p.mouthWave': '口の線の波',
    'p.mouthTongue': '舌を出す',

    't.yawMax': '左右の上限(°)',
    't.upMax': '上向きの上限(°)',
    't.downMax': '下向きの上限(°)',
    't.rollMax': 'かしげの上限(°)',
    't.depth': '顔の奥行き',
    't.sway': '髪の揺れやすさ',
    't.solid': '鼻と口の立体感',
    't.faceFit': '上下の向きで、鼻と口を目と一緒に動かす',
    't.mouthFit': '横向きで、口の形を左右に崩さない',
    't.mouthDownSize': '下向きで、口を小さくする',
    't.mouthPitchBend': '上下の向きで、口を顔の丸みに沿って曲げる',
    't.eyeFit': '横向きで、目と眉を、あご先に合わせて動かす',
    't.headTilt': '斜めで、顔の中心線を傾ける',
    't.faceDown': '下向きで、ほほの輪郭を、目と一緒に下げる',
    't.turn': '振り向きの髪の流れ',
    't.strand': '髪の房ごとのばらつき',
    't.fluff': '毛束のふわふわ',
    't.exprLive': '表情の切り替わりのはずみ',
    't.link': 'まゆ・下まぶたの連動',
    't.browBounce': 'まゆのはずみ（目の開きについて）',
    't.bodyMove': '体の動き（呼吸・遅れ・ひねり）',
    't.bodyTurn': '体も一緒に向く（顔を左右に向けたとき）',
    't.legSway': '足元からのゆれ（全身のモデル）',
    't.lash': 'まつげの張り出し（横向きで、奥の目尻のまつげが輪郭の外へ出る）',

    'et.puru': '瞳のぷるん',
    'et.lens': '瞳の中のふくらみ',
    'et.shimmer': '瞳のうるみ',
    'et.gazeBounce': '視線のはずみ',
    'u.sway': '髪と飾りの揺れ',
    'u.body': '体の動き（呼吸・ゆれ）',
    'u.puru': '瞳のぷるん',
    'km.open': '開き（倍率）',
    'km.width': '幅（倍率）',
    'km.y': '上下の位置',
    'ph.gain': '大きさ',
    'ph.k': '速さ',
    'ph.c': '止まりやすさ',
  },
};

const listeners = [];
let curLang = 'zh';

export function initLang(q) {
  const fromUrl = q && q.get('lang');
  if (fromUrl === 'zh' || fromUrl === 'ja') {
    curLang = fromUrl;
  } else {
    try {
      const saved = localStorage.getItem(LANG_KEY);
      if (saved === 'zh' || saved === 'ja') curLang = saved;
    } catch (e) { /* ignore storage errors */ }
  }
  applyDomLang();
  return curLang;
}

export function getLang() {
  return curLang;
}

export function t(key, vars) {
  const table = DICT[curLang] || DICT.zh;
  let s = table[key] ?? DICT.zh[key] ?? key;
  if (vars) for (const k in vars) s = s.replaceAll('{' + k + '}', String(vars[k]));
  return s;
}

export function exprLabel(name) {
  return (EXPR_LABELS[curLang] && EXPR_LABELS[curLang][name]) || name;
}

export function vowelLabel(v) {
  return (VOWEL_LABELS[curLang] && VOWEL_LABELS[curLang][v]) || v;
}

export function onLangChange(fn) {
  listeners.push(fn);
}

export function applyDomLang() {
  document.documentElement.lang = curLang === 'ja' ? 'ja' : 'zh-CN';
  document.title = (typeof window !== 'undefined' && window.__K2D_TITLE) || t('meta.title');
  for (const el of document.querySelectorAll('[data-i18n]')) {
    el.textContent = t(el.dataset.i18n);
  }
  for (const el of document.querySelectorAll('[data-i18n-title]')) {
    el.title = t(el.dataset.i18nTitle);
  }
}

export function setLang(lang, save = true) {
  if (lang !== 'zh' && lang !== 'ja') return;
  curLang = lang;
  if (save) {
    try { localStorage.setItem(LANG_KEY, lang); } catch (e) { /* ignore */ }
  }
  applyDomLang();
  for (const fn of listeners) fn(curLang);
}
