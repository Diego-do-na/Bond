export const es = {
  app: {
    brand: "Bond",
    privacyFooter: "Tus datos se tachan en tu compu antes de salir a internet.",
  },
  common: {
    fuga: "fuga",
    fugaPlural: "fugas",
    baja: "baja",
    reclamo: "reclamo",
    miniApp: "mini-app",
  },
  loading: {
    title: "Preparando el análisis…",
    description: "Estamos preparando tus estados de cuenta de forma segura.",
  },
  error: {
    retry: "Reintentar",
  },
  upload: {
    title: "Sube tus estados de cuenta",
    subtitle:
      "Arrastra de 3 a 6 archivos CSV o PDF para detectar fugas de dinero y preparar tus bajas automáticamente.",
    privacyTitle: "Aviso de privacidad",
    privacyText: "Tus datos se tachan en tu compu antes de salir a internet",
    privacyHint:
      "Nombres, tarjetas, CLABEs y correos se ocultan localmente antes de consultar cualquier agente.",
    selectedFiles: "Archivos seleccionados",
    clearFiles: "Quitar todos",
    removeFile: "Quitar",
    profileTitle: "Datos para correos de baja",
    profileSubtitle:
      "Opcionales. Solo se usan en tu compu para llenar las plantillas de cancelación o reclamo.",
    nameLabel: "Nombre completo",
    emailLabel: "Correo electrónico",
    last4Label: "Últimos 4 dígitos",
    optional: "opcional",
    analyze: "Analizar",
    analyzing: "Analizando...",
    demo: "Probar con datos de ejemplo",
    loadingDemo: "Cargando ejemplo...",
  },
  privacy: {
    title: "Tachado",
  },
  agents: {
    title: "Agentes trabajando",
  },
  report: {
    title: "Reporte de fugas",
  },
  actions: {
    title: "Acciones",
    sendCancel: "Enviar baja",
    sendClaim: "Enviar reclamo",
    replace: "Reemplazar por mini-app",
  },
  miniApp: {
    title: "Tu mini-app propia",
  },
  summary: {
    title: "Resumen",
    reset: "Analizar otros estados",
  },
} as const;

export default es;
