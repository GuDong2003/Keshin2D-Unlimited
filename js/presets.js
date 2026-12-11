// 角色无关的引擎参数表（支持 i18n 双语热切换，底层 key 与所有现有模型完全兼容）

export const PARAMS = [
  { key: 'yaw', label: '头部左右', i18nKey: 'p.yaw', min: -30, max: 30, def: 0, k: 9 },
  { key: 'pitch', label: '头部上下', i18nKey: 'p.pitch', min: -25, max: 25, def: 0, k: 9 },
  { key: 'roll', label: '头部歪斜', i18nKey: 'p.roll', min: -45, max: 45, def: 0, k: 9 },
  { key: 'bodyX', label: '身体左右', i18nKey: 'p.bodyX', min: -1, max: 1, def: 0, k: 5 },
  { key: 'eyeR', label: '右眼（画面左）', i18nKey: 'p.eyeR', min: 0, max: 1.2, def: 1, k: 45 },
  { key: 'eyeL', label: '左眼（画面右）', i18nKey: 'p.eyeL', min: 0, max: 1.2, def: 1, k: 45 },
  { key: 'eyeSmile', label: '笑眼程度', i18nKey: 'p.eyeSmile', min: 0, max: 1, def: 0, k: 18 },
  { key: 'gazeX', label: '视线左右', i18nKey: 'p.gazeX', min: -1, max: 1, def: 0, k: 24 },
  { key: 'gazeY', label: '视线上下', i18nKey: 'p.gazeY', min: -1, max: 1, def: 0, k: 24 },
  { key: 'browY', label: '眉毛上下', i18nKey: 'p.browY', min: -1, max: 1, def: 0, k: 16 },
  { key: 'browAngle', label: '眉毛角度', i18nKey: 'p.browAngle', min: -1, max: 1, def: 0, k: 16 },
  { key: 'browShow', label: '眉毛透发强度', i18nKey: 'p.browShow', min: 0, max: 1, def: 0, k: 12 },
  { key: 'eyeTilt', label: '眼型倾斜（困−/怒+）', i18nKey: 'p.eyeTilt', min: -1, max: 1, def: 0, k: 18 },
  { key: 'eyeJito', label: '死鱼眼', i18nKey: 'p.eyeJito', min: 0, max: 1, def: 0, k: 18 },
  { key: 'eyeShut', label: '紧闭双眼', i18nKey: 'p.eyeShut', min: 0, max: 1, def: 0, k: 18 },
  { key: 'irisSize', label: '瞳孔大小', i18nKey: 'p.irisSize', min: -1, max: 1, def: 0, k: 18 },
  { key: 'cheek', label: '脸颊红晕', i18nKey: 'p.cheek', min: 0, max: 1, def: 0, k: 10 },
  { key: 'browForm', label: '眉形弧度', i18nKey: 'p.browForm', min: -1, max: 1, def: 0, k: 16 },
  { key: 'mouthOpen', label: '张口幅度', i18nKey: 'p.mouthOpen', min: 0, max: 1, def: 0, k: 32 },
  { key: 'mouthForm', label: '嘴角弧度', i18nKey: 'p.mouthForm', min: -1, max: 1, def: 0, k: 16 },
  { key: 'mouthWidth', label: '嘴巴宽度', i18nKey: 'p.mouthWidth', min: 0.4, max: 1.3, def: 1, k: 20 },
  { key: 'mouthWave', label: '波浪嘴', i18nKey: 'p.mouthWave', min: 0, max: 1, def: 0, k: 14 },
  { key: 'mouthTongue', label: '伸舌头', i18nKey: 'p.mouthTongue', min: 0, max: 1, def: 0, k: 14 },
];

export const TUNE = [
  { key: 'yawMax', label: '左右转头上限 (°)', i18nKey: 't.yawMax', min: 5, max: 33, def: 20, step: 0.5 },
  { key: 'upMax', label: '抬头上限 (°)', i18nKey: 't.upMax', min: 0, max: 16, def: 5, step: 0.5 },
  { key: 'downMax', label: '低头上限 (°)', i18nKey: 't.downMax', min: 0, max: 31, def: 5, step: 0.5 },
  { key: 'rollMax', label: '歪头上限 (°)', i18nKey: 't.rollMax', min: 0, max: 25, def: 18, step: 0.5 },
  { key: 'depth', label: '面部立体深度', i18nKey: 't.depth', min: 0.5, max: 1.3, def: 1 },
  { key: 'sway', label: '头发摇晃幅度', i18nKey: 't.sway', min: 0, max: 2.5, def: 1.5 },
  { key: 'solid', label: '鼻口立体视差', i18nKey: 't.solid', min: 0, max: 2, def: 1 },
  { key: 'faceFit', label: '抬头/低头时鼻口跟随眼睛', i18nKey: 't.faceFit', min: 0, max: 1, def: 0 },
  { key: 'mouthFit', label: '侧头时保持嘴型不畸变', i18nKey: 't.mouthFit', min: 0, max: 1, def: 0 },
  { key: 'mouthDownSize', label: '低头时自然缩小嘴部', i18nKey: 't.mouthDownSize', min: 0, max: 3, def: 0 },
  { key: 'mouthPitchBend', label: '随俯仰弧度弯曲嘴型', i18nKey: 't.mouthPitchBend', min: 0, max: 2, def: 0 },
  { key: 'eyeFit', label: '侧头时眉眼对齐下巴中心', i18nKey: 't.eyeFit', min: 0, max: 1.3, def: 0 },
  { key: 'headTilt', label: '斜视时脸部中轴自然倾斜', i18nKey: 't.headTilt', min: 0, max: 1.6, def: 0 },
  { key: 'faceDown', label: '低头时脸颊轮廓随眼睛下沉', i18nKey: 't.faceDown', min: 0, max: 1.5, def: 0 },
  { key: 'turn', label: '转头发丝惯性飘动', i18nKey: 't.turn', min: 0, max: 2, def: 1 },
  { key: 'strand', label: '左右发束摇晃差异', i18nKey: 't.strand', min: 0, max: 2, def: 1 },
  { key: 'fluff', label: '发束蓬松弹性', i18nKey: 't.fluff', min: 0, max: 2.5, def: 1 },
  { key: 'exprLive', label: '表情切换弹性过渡', i18nKey: 't.exprLive', min: 0, max: 2, def: 1 },
  { key: 'link', label: '眉眼下睑自然联动', i18nKey: 't.link', min: 0, max: 2, def: 1 },
  { key: 'browBounce', label: '眨眼时眉毛微弹', i18nKey: 't.browBounce', min: 0, max: 2, def: 0 },
  { key: 'bodyMove', label: '身体呼吸与惯性晃动', i18nKey: 't.bodyMove', min: 0, max: 2, def: 1 },
  { key: 'bodyTurn', label: '转头时带动身体微转', i18nKey: 't.bodyTurn', min: 0, max: 2, def: 0 },
  { key: 'legSway', label: '全身脚步重心微晃', i18nKey: 't.legSway', min: 0, max: 2, def: 0 },
  { key: 'lash', label: '侧头时远侧睫毛透出轮廓', i18nKey: 't.lash', min: 0, max: 1.5, def: 0 },
];

export const EYE_TUNE = [
  { key: 'puru', label: '瞳孔果冻弹动', i18nKey: 'et.puru', min: 0, max: 2, def: 1 },
  { key: 'lens', label: '瞳孔内部缩放感', i18nKey: 'et.lens', min: 0, max: 2, def: 1 },
  { key: 'shimmer', label: '眼神水润微颤', i18nKey: 'et.shimmer', min: 0, max: 2, def: 1 },
  { key: 'gazeBounce', label: '视线切换回弹', i18nKey: 'et.gazeBounce', min: 0, max: 2, def: 1 },
];

export const USER_ITEMS = [
  { key: 'sway', label: '头发与配件摇晃', i18nKey: 'u.sway', min: 0, max: 1.5, def: 1, step: 0.05 },
  { key: 'body', label: '身体呼吸与晃动', i18nKey: 'u.body', min: 0, max: 1.5, def: 1, step: 0.05 },
  { key: 'puru', label: '瞳孔果冻弹动', i18nKey: 'u.puru', min: 0, max: 1.5, def: 1, step: 0.05 },
];

export const EXPR = {
  '通常': {},
  'にこ': { eyeSmile: 1, eyeMul: 0, mouthForm: 0.42 },
  '笑顔': { eyeSmile: 1, eyeMul: 0, mouthForm: 0.55, browY: 0.25 },
  '閉じ目': { eyeMul: 0 },
  '怒り': { browAngle: 1, browY: -0.4, browShow: 1, mouthForm: -0.65, eyeMul: 0.86 },
  '蔑む': { diffs: ['蔑む', '闇'], eyeMul: 0.82, browShow: 1, browAngle: 0.35, browY: -0.3, mouthForm: -0.4 },
  '青ざめ': { diffs: ['青ざめ', '涙'], mouthForm: -0.25, browAngle: -0.8, browShow: 0.6 },
  '照れ': { diffs: ['赤面'], mouthForm: 0.22, browAngle: -0.3 },
  'ハート': { diffs: ['赤面', 'ハート'], mouthForm: 0.30 },
  'キラキラ': { diffs: ['しいたけ'], mouthForm: 0.48, browY: 0.4 },
  'ぐるぐる': { diffs: ['ぐるぐる', '汗'], mouthForm: -0.55, browAngle: -0.8, browShow: 0.6 },
  '闇': { diffs: ['黒', '闇'], mouthForm: 0.28, eyeMul: 0.9 },
  'ω': { mouthWave: 1, mouthForm: 0.12 },
  'てへ': { diffs: ['赤面'], mouthTongue: 1, mouthForm: 0.28, browAngle: -0.3 },
};
