// 界面共用文案与格式化工具，保证各页面的状态、类型和时间显示一致。

export const STATUS_LABELS = {
  ready: '已就绪',
  processing: '索引中',
  failed: '失败',
};

export const FILE_TYPE_LABELS = {
  pdf: 'PDF',
  docx: 'Word',
  pptx: 'PPT',
};

export const FILE_TYPE_OPTIONS = [
  { value: '', label: '全部类型' },
  { value: 'pdf', label: 'PDF 文档' },
  { value: 'docx', label: 'Word 文档' },
  { value: 'pptx', label: 'PPT 演示' },
];

export const DIFFICULTY_LABELS = {
  easy: '简单',
  medium: '中等',
  hard: '较难',
};

const UNITS = ['B', 'KB', 'MB', 'GB'];

export function formatBytes(bytes) {
  const size = Number(bytes) || 0;
  if (size <= 0) return '0 B';
  let value = size;
  let unit = 0;
  while (value >= 1024 && unit < UNITS.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value >= 100 || unit === 0 ? Math.round(value) : value.toFixed(1)} ${UNITS[unit]}`;
}

export function formatDateTime(value) {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '—';
  const pad = (part) => String(part).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(
    date.getHours()
  )}:${pad(date.getMinutes())}`;
}

/** 兜底翻译后端返回的英文错误；未命中时回退为通用中文提示。 */
const BACKEND_MESSAGES = {
  'Document not found.': '未找到该文档。',
  'Conversation not found.': '未找到该会话。',
  'Indexing failed. Check the server log for details.': '索引失败，请查看服务端日志了解详情。',
  'The PDF file could not be parsed.': 'PDF 文件解析失败，请确认文件未损坏。',
  'The DOCX file could not be parsed.': 'Word 文档解析失败，请确认文件未损坏。',
  'The uploaded document contains no extractable text.': '文档中没有可提取的文字内容。',
};

export function localizeServerMessage(message) {
  if (!message) return '';
  return BACKEND_MESSAGES[message] || message;
}
