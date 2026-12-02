// Resolve the PDF.js worker as a real asset URL so Webpack fingerprints and
// emits it for production. Tests map this module to pdfWorkerSrc.testing.js
// because Jest cannot evaluate `import.meta.url`.
const pdfWorkerSrc = new URL('pdfjs-dist/build/pdf.worker.min.js', import.meta.url).toString();

export default pdfWorkerSrc;
