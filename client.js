/**
 * DSH Visio — browser half: the panel, the floating canvas and their styles.
 *
 * Loaded through the host's module loader (no bundler), so this file stays a
 * single module. Read it top to bottom:
 *
 *   locale      zh/en dictionaries, one key set, checked by the contract test
 *   helpers     formatting, storage (all access goes through `store`), sizes
 *   CSS         base + polish stylesheets, injected by <style> in the panel
 *   widgets     Btn, Field, NumberField, ColorField, Icon
 *   VisioPanel  the sidebar panel: commands, canvas interaction, render
 *   inspector   ShapeInspector, the right-hand property pane
 *   dialogs     GuideDialog (onboarding), CreateDialog (new drawing)
 *   float       the draggable floating canvas + its launcher bubble
 *   register    sidebar slot, panel, overlay slot
 *
 * Stylesheets stack in this order and later ones win: CSS -> CSS_POLISH ->
 * CSS_FLOAT -> CSS_REFRESH. A rule that "does not apply" is usually an earlier
 * layer with higher specificity, not a missing rule.
 */
window.__ModuleLoader__.load({
  id: 'dsh-visio',
  factory(require) {
    const React = require('react')
    const h = React.createElement
    const { useCallback, useEffect, useMemo, useRef, useState } = React

    const NS = 'dsh-visio'
    const ROUTE = 'dsh-visio'
    const PANEL_ID = 'dsh-visio'
    const POLL_MS = 2500
    // Bumped with every release: the footer shows it, so a stale bundle is obvious.
    const CLIENT_BUILD = '1.24.15'

    // Preferences live in localStorage, which throws in private mode and when the
    // host disables storage. One guarded wrapper keeps every call site honest and
    // the panel working when storage is unavailable.
    const FOLDER_KEY = 'dsh-visio.folder'
    const FOLLOW_KEY = 'dsh-visio.follow'
    const TABS_KEY = 'dsh-visio.tabs'
    const TABS_ACTIVE = 'dsh-visio.tab'
    const GUIDE_KEY = 'dsh-visio.guide'
    const store = {
      get(key, fallback = '') {
        try { return window.localStorage.getItem(key) ?? fallback } catch { return fallback }
      },
      set(key, value) {
        try { window.localStorage.setItem(key, String(value)) } catch { /* best effort */ }
      },
      drop(key) {
        try { window.localStorage.removeItem(key) } catch { /* best effort */ }
      },
      json(key, fallback = null) {
        try {
          const raw = window.localStorage.getItem(key)
          return raw === null ? fallback : (JSON.parse(raw) ?? fallback)
        } catch { return fallback }
      },
    }

    /* ------------------------------------------------------------- locale */

    const zh = {
      nav: 'Visio 图纸',
      agentOn: 'Agent 已连接',
      agentOff: 'Agent 关',
      agentDetached: '独立模式',
      agentDetachedTip: '面板没拿到 Host 的工具服务：图纸照常编辑，但模型看不到这四个 visio 工具',
      agentLinkTip: '四个 visio 工具已注册给 Agent，面板与模型共享同一份图纸',
      agentTip: 'AI 画图工具：允许 Agent 调用 visio 工具读写图纸；关闭后模型不再有画图权限（面板编辑不受影响）',
      title: 'Visio 图纸',
      subtitle: '读取、创建、修改 .vsdx，并实时预览',
      files: '图纸文件',
      shapes: '形状',
      pages: '页面',
      folder: '文件夹',
      chooseFolder: '选择文件夹',
      refresh: '刷新',
      newFile: '新建',
      openFile: '打开',
      noFiles: '这个文件夹里没有 .vsdx 文件',
      noDocTitle: '还没有打开图纸',
      noDocBody: '从左侧选择一个 .vsdx，或者新建一张空白图纸。预览、修改和保存都在这里完成，不需要安装 Visio。',
      tabClose: '关闭标签',
      previewGaps: '预览近似',
      folderMissing: '这个目录不存在了，换一个目录或点「…」重新选择',
      inspectorNeedsDoc: '先打开一张图纸',
      followOn: '跟随工作目录',
      followOff: '手动选择',
      followTip: '默认跟着 Agent 当前所在的工作目录走：模型刚生成或改过的图纸会直接出现在列表里；手动选目录后转为手动模式',
      guideOpen: '查看新手指引',
      guideTitle: '四步画出第一张图',
      guideIntro: '跟着走一遍，后面就都是肌肉记忆了。',
      guideStep1: '选文件夹',
      guideStep1Body: '默认跟随 Agent 所在工作目录；也可直接输入路径或点「…」手动切换文件夹。',
      guideStep2: '打开或新建图纸',
      guideStep2Body: '在「图纸文件」标签页点开现有 .vsdx，或点右上角「新建」创建空白图纸；每次保存自动留 .bak 备份。',
      guideStep3: '画布绘制与连线',
      guideStep3Body: '左侧添加形状，右侧调整文字、配色与直角/直线样式；拖图形绿点拉出连线；画布左上角切换工具，右键拖动平移，Ctrl+滚轮缩放。',
      guideStep4: '让 Agent 帮你画',
      guideStep4Body: '直接说“画一张登录流程图”，模型会调 visio_* 工具读写图纸并实时刷新预览；顶部开关可随时停用。',
      guideDismiss: '不再显示',
      guideClose: '知道了',
      tourStart: '开始引导',
      tourNext: '下一步',
      tourPrev: '上一步',
      tourDone: '完成',
      tourSkip: '跳过引导',
      tourProgress: '第 {n} 步 / 共 4 步',
      guideShortcuts: 'Ctrl+Z 撤销 · Ctrl+Y 重做 · Ctrl+D 复制 · Del 删除 · 右键拖动 平移 · Ctrl+滚轮 缩放',
      emptyFolder: '（未选择文件夹）',
      page: '页',
      shape: '形状',
      connector: '连接线',
      textShape: '文本',
      noShapes: '这一页还没有形状',
      selectShape: '在预览或列表里点一个形状来编辑。',
      selectShapeHint: '在画布或左侧列表点选一个形状，这里会显示它的文字、位置、样式和数据。',
      quickTips: '画布操作',
      tipSelect: '点选形状编辑文字、位置与样式',
      tipConnect: '拖图形边上的绿点拉出连线',
      tipPan: '右键拖动平移，Ctrl+滚轮缩放',
      tipKeys: 'Del 删除 · Ctrl+Z 撤销 · Ctrl+D 复制',
      properties: '属性',
      inspectorEmpty: '打开图纸后，这里会显示选中形状的属性。',
      text: '文本',
      textPlaceholder: '形状文字（支持多行）',
      geometry: '位置与大小',
      outOfPage: '已超出页面范围',
      lineKind: '直线',
      rotation: '旋转 °',
      lineToolOn: '直线工具：在画布上按住拖动画一条线',
      lineToolOff: '已退出直线工具',
      lineDrawn: '已画一条直线',
      linkFromPort: '已选起点，拖到另一个图形完成连线',
      connectHint: '从图形边上的圆点拖到另一个图形即可连线',
      occlusion: '遮挡',
      route: '走线',
      connStyle: '连线样式',
      routeOrtho: '直角折线',
      routeStraight: '直线斜线',
      routeHint: '拖动线上的蓝色手柄：横线上下移、竖线左右移，端点不动',
      route_up: '上方',
      route_down: '下方',
      route_left: '左侧',
      route_right: '右侧',
      route_auto: '自动',
      patternSolid: '实线',
      patternDash: '虚线',
      patternDot: '点线',
      patternDashDot: '点划线',
      patternNone: '无',
      linkTool: '连线工具',
      needTarget: '没有对准任何形状，端点未移动',
      linkPickTarget: '已选起点 #{id}，再点目标形状完成连线',
      textBg: '文字背景遮挡',
      textBgHint: '打开后文本框带白底，会遮住下面的连线',
      snapBack: '拉回页面',
      x: 'X',
      y: 'Y',
      width: '宽',
      height: '高',
      style: '外观',
      fillType: '填充方式',
      fillSolid: '纯色',
      fillGradient: '渐变',
      fillPattern: '图案',
      fillNone: '无',
      gradientFrom: '起始色',
      gradientTo: '结束色',
      gradientAngle: '角度',
      patternStyle: '线纹',
      patternH: '横线',
      patternV: '竖线',
      patternD1: '斜线',
      patternD2: '反斜线',
      patternGrid: '网格',
      patternBack: '底色',
      shadow: '阴影',
      shadowOn: '显示阴影',
      shadowX: '右移',
      shadowY: '下移',
      shadowColor: '阴影色',
      textLayout: '文字排版',
      horizontalText: '横排',
      verticalText: '竖排文字',
      bullets: '项目符号',
      junction: '汇合点',
      addJunction: '在中间加汇合点',
      junctionHint: '别的线可以粘到这个点上',
      fill: '填充',
      line: '线条',
      linePattern: '线型',
      weight: '线宽',
      shapeData: '形状数据',
      noProps: '暂无自定义属性',
      addProp: '添加属性',
      propName: '属性名',
      propValue: '值',
      deleteShape: '删除形状',
      deleteHint: '删除后仍可用 Ctrl+Z 撤销',
      connectTo: '连接到',
      connect: '加连接线',
      connectedTo: '已连接到 #{id}',
      duplicatedAs: '已复制并连接 #{id}',
      startDir: '起点方向',
      endDir: '终点方向',
      portStartTip: '起点 · 拖到另一个图形',
      tipLength: '长 {len} in',
      tipFromTo: '起点 #{from} → 终点 #{to}',
      tipNewStart: '新起点',
      tipNewEnd: '新终点',
      tipAltFree: ' (Alt 自由放置)',
      tipOffsetY: '竖直偏移 {dy} in',
      tipOffsetX: '水平偏移 {dx} in',
      tipSnap: '[对齐]',
      tipFine: '[精细]',
      connectLabel: '连接线文字',
      tools: '添加形状',
      addRect: '矩形',
      addEllipse: '椭圆',
      addLine: '直线',
      addText: '文本',
      createTitle: '新建 Visio 图纸',
      createName: '文件名',
      createNameHint: '可以省略 .vsdx 后缀',
      createPage: '页面',
      createTitleField: '标题（可选）',
      createTitleHint: '会作为文本形状放在页面顶部',
      createCustom: '自定义',
      createIn: '保存到',
      create: '创建',
      cancel: '取消',
      sizeA4L: 'A4 横向 11.69 × 8.27',
      sizeA4P: 'A4 纵向 8.27 × 11.69',
      sizeA3L: 'A3 横向 16.54 × 11.69',
      sizeLetterL: 'Letter 横向 11 × 8.5',
      deleteConfirm: '删除形状 #{id}？这会同时删除与它相连的连接线。',
      saved: '已保存',
      busy: '正在处理…',
      refreshing: '正在刷新…',
      readOnlyHint: '每次保存都会在旁边留一份 .bak-时间戳 备份（保留最近 20 份）。',
      loadError: '无法读取图纸',
      createFailed: '新建失败',
      retry: '重试',
      pythonMissing: '找不到 Python 解释器，图纸引擎无法运行。请确认 python 在 PATH 中，或在插件配置里设置 pythonPath。',
      folderMissing: '默认文件夹不存在，请选择一个文件夹。',
      shapesCount: '{count} 个形状',
      pageOf: '第 {page} / {total} 页',
      selected: '已选中 #{id}',
      deselect: '取消选择',
      unnamed: '（未命名）',
      preview: '实时预览',
      lang: 'zh',
      stencil: '模具（.vssx）',
      stencilPlaceholder: '模具文件路径',
      stencilHint: '填一个 .vssx/.vstx 路径后点载入，即可把里面的母版插进图纸。',
      load: '载入',
      gridToggle: '网格：显示 / 隐藏（导出跟随此开关）',
      export: '导出',
      validate: '检查关系',
      validateClean: '关系检查通过：没有空关系或悬空端点',
      validateIssues: '关系检查：',
      exportPng: '导出 PNG',
      exportSvg: '导出 SVG',
      exported: '已导出',
      exportedBrowser: '已通过浏览器导出 PNG（当前未安装 Pillow，已直接下载）',
      pythonSetupTitle: '需要 Python 3.9+ 运行图纸引擎',
      pythonSetupBody: '本插件无需安装 Visio 或 Office，但需要本机具备 Python 3.9+。你可以一键安装官方便携版，或手动安装后点击「重新检测」。',
      pythonInstallBtn: '一键安装便携 Python（约 11 MB）',
      pythonInstalling: '正在下载并配置便携 Python…',
      pythonInstallHint: '仅在你点击后才会从 python.org 下载官方精简包并解压到 ~/.dsh/visio-python/。',
      pythonInstallDone: '便携 Python 已就绪，无需重启即可使用。',
      pythonRecheck: '重新检测',
      pythonRechecking: '正在检测…',
      pythonManualLabel: '或手动安装：',
      copyCmd: '复制命令',
      copied: '已复制',
      pythonDownloadLink: '前往 python.org 下载',
      undo: '撤销',
      redo: '重做',
      undoHint: '撤销上一步 (Ctrl+Z)',
      shortcutHint: 'Del 删除 · Ctrl+Z 撤销 · Ctrl+Y 重做 · 右键拖动平移',
      redoHint: '重做 (Ctrl+Shift+Z / Ctrl+Y)',
      zoomIn: '放大（Ctrl+滚轮）',
      zoomOut: '缩小（Ctrl+滚轮）',
      zoomFit: '适应',
      handTool: '抓手（拖动平移）',
      dockLink: '连线',
      dockPan: '移动',
      dockGrid: '网格',
      dockIds: '#编号',
      idsToggle: '在画布上显示/隐藏形状编号',
      filterShapes: '筛选 #ID 或文字…',
      toggleTree: '显示/隐藏左侧列表',
      toggleInspector: '显示/隐藏右侧属性',
      floatTip: '打开浮动画布窗口（可拖动、可改大小）',
      floatTitle: 'Visio 图纸 · 浮动画布',
      floatMove: '拖动移动',
      floatReset: '复位位置（Esc 关闭）',
      floatClose: '收起窗口',
      fixUnits: '修复单位',
      fixUnitsTip: '把文件里标错的单位（U=MM/PT）改回 Visio 内部单位，修正 Visio 打开时页面/字号/线宽异常',
      autosave: '自动保存',
      externalChanged: '文件已在别处更新，预览已刷新',
      opFailed: '操作失败',
      localOnly: '本地处理',
      noVisioNeeded: '无需安装 Visio',
      close: '关闭',
      moreActions: '更多操作',
      selectTool: '选择工具 (Esc)',
      dockSelect: '选择',
      dockLine: '直线',
    }

    const en = {
      nav: 'Visio drawings',
      agentOn: 'Agent linked',
      agentOff: 'Agent off',
      agentDetached: 'Standalone',
      agentDetachedTip: 'The Host exposed no tools service: drawing still works, the model just cannot call the four visio tools',
      agentLinkTip: 'The four visio tools are registered; the panel and the model share the same drawings',
      agentTip: 'AI drawing tool: let the agent read and edit drawings through the visio tool. Off = no drawing access for the model; the panel still works.',
      title: 'Visio drawings',
      subtitle: 'Read, create and edit .vsdx with a live preview',
      files: 'Drawings',
      shapes: 'Shapes',
      pages: 'Pages',
      folder: 'Folder',
      chooseFolder: 'Choose folder',
      refresh: 'Refresh',
      newFile: 'New',
      openFile: 'Open',
      noFiles: 'No .vsdx files in this folder',
      noDocTitle: 'No drawing open',
      noDocBody: 'Pick a .vsdx on the left, or create a blank drawing. Preview, edits and saves all happen here — Visio is not required.',
      tabClose: 'Close tab',
      previewGaps: 'Preview approximates',
      folderMissing: 'That folder is gone — pick another one with …',
      inspectorNeedsDoc: 'Open a drawing first',
      followOn: 'Follow workspace',
      followOff: 'Manual pick',
      followTip: 'Follows the workspace the agent is working in, so drawings it just made are already listed. Picking a folder switches to manual.',
      guideOpen: 'Open the quick start guide',
      guideTitle: 'Four steps to your first drawing',
      guideIntro: 'Walk through it once; the rest is muscle memory.',
      guideStep1: 'Pick a folder',
      guideStep1Body: 'Follows the agent workspace by default. Type a path or click … to switch folders manually.',
      guideStep2: 'Open or create',
      guideStep2Body: 'Open a .vsdx in the Drawings tab or click New in the header. Every save keeps an automatic .bak backup.',
      guideStep3: 'Draw & connect',
      guideStep3Body: 'Add shapes on the left and style text, colors, or right-angle/straight lines on the right; drag green edge dots to connect; right-drag to pan, Ctrl+wheel to zoom.',
      guideStep4: 'Let the agent draw',
      guideStep4Body: 'Ask for "a login flow diagram" — the model uses visio_* tools and updates this preview live. Toggle the header switch anytime.',
      guideDismiss: "Don't show again",
      guideClose: 'Got it',
      tourStart: 'Start the tour',
      tourNext: 'Next',
      tourPrev: 'Back',
      tourDone: 'Done',
      tourSkip: 'Skip the tour',
      tourProgress: 'Step {n} of 4',
      guideShortcuts: 'Ctrl+Z undo · Ctrl+Y redo · Ctrl+D duplicate · Del delete · Right-drag pan · Ctrl+wheel zoom',
      emptyFolder: '(no folder selected)',
      page: 'Page',
      shape: 'Shape',
      connector: 'Connector',
      textShape: 'Text',
      noShapes: 'This page has no shapes yet',
      selectShape: 'Click a shape in the preview or the list to edit it.',
      selectShapeHint: 'Pick a shape on the canvas or in the list to edit its text, position, style and data.',
      quickTips: 'Canvas tips',
      tipSelect: 'Click any shape to edit text & style',
      tipConnect: 'Drag green edge dots to connect',
      tipPan: 'Right-drag to pan, Ctrl+wheel to zoom',
      tipKeys: 'Del delete · Ctrl+Z undo · Ctrl+D clone',
      properties: 'Properties',
      inspectorEmpty: 'Open a drawing, then select a shape to edit its properties here.',
      text: 'Text',
      textPlaceholder: 'Shape text (multi-line)',
      geometry: 'Position and size',
      outOfPage: 'Outside the page',
      lineKind: 'Line',
      rotation: 'Rotation °',
      lineToolOn: 'Line tool: drag on the canvas to draw a line',
      lineToolOff: 'Line tool off',
      lineDrawn: 'Line drawn',
      linkFromPort: 'Start point set, drag to another shape',
      connectHint: 'Drag from a dot on a shape edge to another shape to connect',
      occlusion: 'Occlusion',
      route: 'Routing',
      connStyle: 'Connector style',
      routeOrtho: 'Right-angle',
      routeStraight: 'Straight',
      routeHint: 'Drag the blue handles: a horizontal run moves up/down, a vertical one moves sideways; the ends stay put',
      route_up: 'Over',
      route_down: 'Under',
      route_left: 'Left',
      route_right: 'Right',
      route_auto: 'Auto',
      patternSolid: 'Solid',
      patternDash: 'Dash',
      patternDot: 'Dot',
      patternDashDot: 'Dash-dot',
      patternNone: 'None',
      linkTool: 'Connect tool',
      needTarget: 'Not aligned with any shape; the end was not moved',
      linkPickTarget: 'Start #{id} picked, now click the target shape',
      textBg: 'Opaque text background',
      textBgHint: 'Paints a white block behind the text so it hides lines underneath',
      snapBack: 'Bring back',
      x: 'X',
      y: 'Y',
      width: 'W',
      height: 'H',
      style: 'Appearance',
      fillType: 'Fill',
      fillSolid: 'Solid',
      fillGradient: 'Gradient',
      fillPattern: 'Pattern',
      fillNone: 'None',
      gradientFrom: 'From',
      gradientTo: 'To',
      gradientAngle: 'Angle',
      patternStyle: 'Hatch',
      patternH: 'Horizontal',
      patternV: 'Vertical',
      patternD1: 'Diagonal',
      patternD2: 'Back diag.',
      patternGrid: 'Grid',
      patternBack: 'Back',
      shadow: 'Shadow',
      shadowOn: 'Drop shadow',
      shadowX: 'Offset X',
      shadowY: 'Offset Y',
      shadowColor: 'Colour',
      textLayout: 'Text layout',
      horizontalText: 'Horizontal',
      verticalText: 'Vertical text',
      bullets: 'Bullets',
      junction: 'Junction',
      addJunction: 'Add a junction',
      junctionHint: 'Other lines can glue to this point',
      fill: 'Fill',
      line: 'Line',
      linePattern: 'Line pattern',
      weight: 'Weight',
      shapeData: 'Shape data',
      noProps: 'No custom properties',
      addProp: 'Add property',
      propName: 'Name',
      propValue: 'Value',
      deleteShape: 'Delete shape',
      deleteHint: 'You can undo this with Ctrl+Z',
      connectTo: 'Connect to',
      connect: 'Add connector',
      connectedTo: 'Connected to #{id}',
      duplicatedAs: 'Duplicated and linked #{id}',
      startDir: 'Start side',
      endDir: 'End side',
      portStartTip: 'Start point · drag onto another shape',
      tipLength: 'length {len} in',
      tipFromTo: 'start #{from} → end #{to}',
      tipNewStart: 'New start',
      tipNewEnd: 'New end',
      tipAltFree: ' (Alt = free placement)',
      tipOffsetY: 'vertical offset {dy} in',
      tipOffsetX: 'horizontal offset {dx} in',
      tipSnap: '[snap]',
      tipFine: '[fine]',
      connectLabel: 'Connector text',
      tools: 'Add shape',
      addRect: 'Rectangle',
      addEllipse: 'Ellipse',
      addLine: 'Line',
      addText: 'Text',
      createTitle: 'New Visio drawing',
      createName: 'File name',
      createNameHint: '.vsdx is added when omitted',
      createPage: 'Page',
      createTitleField: 'Title (optional)',
      createTitleHint: 'Drawn as a text shape at the top of the page',
      createCustom: 'Custom',
      createIn: 'Save to',
      create: 'Create',
      cancel: 'Cancel',
      sizeA4L: 'A4 landscape 11.69 × 8.27',
      sizeA4P: 'A4 portrait 8.27 × 11.69',
      sizeA3L: 'A3 landscape 16.54 × 11.69',
      sizeLetterL: 'Letter landscape 11 × 8.5',
      deleteConfirm: 'Delete shape #{id}? Its connectors are removed too.',
      saved: 'Saved',
      busy: 'Working…',
      refreshing: 'Refreshing…',
      readOnlyHint: 'Every save keeps a .bak-<timestamp> copy beside the file (last 20 kept).',
      loadError: 'Cannot read the drawing',
      createFailed: 'Create failed',
      retry: 'Retry',
      pythonMissing: 'Python was not found, so the drawing engine cannot run. Make python available on PATH or set pythonPath in the plugin config.',
      folderMissing: 'The default folder does not exist; choose one.',
      shapesCount: '{count} shapes',
      pageOf: 'Page {page} of {total}',
      selected: 'Selected #{id}',
      deselect: 'Clear selection',
      unnamed: '(unnamed)',
      preview: 'Live preview',
      lang: 'en',
      stencil: 'Stencil (.vssx)',
      stencilPlaceholder: 'Path to a .vssx',
      stencilHint: 'Load a .vssx/.vstx to insert its masters into the drawing.',
      load: 'Load',
      gridToggle: 'Grid on/off (export follows this)',
      export: 'Export',
      validate: 'Audit',
      validateClean: 'Relationship check passed: no empty links or floating endpoints',
      validateIssues: 'Relationship check: ',
      exportPng: 'Export PNG',
      exportSvg: 'Export SVG',
      exported: 'Exported',
      exportedBrowser: 'Exported PNG via browser (Pillow not installed; downloaded directly)',
      pythonSetupTitle: 'Python 3.9+ is required for the drawing engine',
      pythonSetupBody: 'No Visio or Office is needed, only Python 3.9+. Install the official portable build in one click, or install Python manually and click Re-check.',
      pythonInstallBtn: 'One-click portable Python (~11 MB)',
      pythonInstalling: 'Downloading & setting up portable Python…',
      pythonInstallHint: 'Only runs when clicked: downloads the official python.org embeddable package into ~/.dsh/visio-python/.',
      pythonInstallDone: 'Portable Python is ready — no restart needed.',
      pythonRecheck: 'Re-check',
      pythonRechecking: 'Checking…',
      pythonManualLabel: 'Or install manually:',
      copyCmd: 'Copy',
      copied: 'Copied',
      pythonDownloadLink: 'Download from python.org',
      undo: 'Undo',
      redo: 'Redo',
      undoHint: 'Undo last step (Ctrl+Z)',
      shortcutHint: 'Del remove · Ctrl+Z undo · Ctrl+Y redo · right-drag pan',
      redoHint: 'Redo (Ctrl+Shift+Z / Ctrl+Y)',
      zoomIn: 'Zoom in (Ctrl+wheel)',
      zoomOut: 'Zoom out (Ctrl+wheel)',
      zoomFit: 'Fit',
      handTool: 'Hand tool (drag to pan)',
      dockLink: 'Link',
      dockPan: 'Pan',
      dockGrid: 'Grid',
      dockIds: '#IDs',
      idsToggle: 'Show or hide shape IDs on canvas',
      filterShapes: 'Filter #ID or text…',
      toggleTree: 'Show or hide the file/shape list',
      toggleInspector: 'Show or hide the inspector',
      floatTip: 'Open the floating Visio canvas (drag and resize)',
      floatTitle: 'Visio drawing · floating canvas',
      floatMove: 'Drag to move',
      floatReset: 'Reset position (Esc closes)',
      floatClose: 'Close window',
      fixUnits: 'Fix units',
      fixUnitsTip: 'Rewrite mislabelled cell units (U=MM/PT) to Visio internal units so page size, font size and line weight match',
      autosave: 'Auto-save',
      externalChanged: 'The file changed elsewhere; preview refreshed',
      opFailed: 'Operation failed',
      localOnly: 'Runs locally',
      noVisioNeeded: 'No Visio needed',
      close: 'Close',
      moreActions: 'More actions',
      selectTool: 'Select tool (Esc)',
      dockSelect: 'Select',
      dockLine: 'Line',
    }

    /* -------------------------------------------------------------- helpers */

    function apiPath(path) {
      const relative = String(path).replace(/^\/+/, '')
      return new URL(relative, document.baseURI).pathname
    }

    async function getJson(path) {
      const response = await fetch(apiPath(path), {
        headers: { accept: 'application/json' },
        credentials: 'same-origin',
      })
      const payload = await response.json().catch(() => null)
      if (!response.ok) throw new Error(payload?.error ?? `HTTP ${response.status}`)
      return payload
    }

    async function postJson(path, body) {
      const response = await fetch(apiPath(path), {
        method: 'POST',
        headers: { 'content-type': 'application/json', accept: 'application/json' },
        credentials: 'same-origin',
        body: JSON.stringify(body),
      })
      const payload = await response.json().catch(() => null)
      if (!response.ok || payload?.ok === false) {
        throw new Error(payload?.error ?? `HTTP ${response.status}`)
      }
      return payload
    }

    function fmtInches(value) {
      const n = Number(value)
      if (!Number.isFinite(n)) return '0'
      return String(Math.round(n * 1000) / 1000)
    }

    function shapeKindLabel(shape, t) {
      if (shape.connector) return t('connector')
      if (shape.line) return t('lineKind')
      if (!shape.geometry || shape.geometry.length === 0) return t('textShape')
      if (shape.geometry.some((g) => String(g).includes('Ellipse'))) return 'Ellipse'
      if (shape.master) return shape.master
      if (shape.geometry.some((g) => String(g).includes('LineTo'))) return 'Rectangle'
      return t('shape')
    }

    function shapeTitle(shape, t) {
      const text = (shape.text || '').replace(/\s+/g, ' ').trim()
      if (text) return text
      if (shape.connector && Array.isArray(shape.connects) && shape.connects.length) {
        const tos = shape.connects.map((c) => '#' + c.to)
        return tos.length >= 2 ? `${tos[0]} → ${tos[1]}` : `→ ${tos[0]}`
      }
      return t('unnamed')
    }

    const SIZES = [
      { id: 'a4l', w: 11.6929, h: 8.2677, label: 'sizeA4L' },
      { id: 'a4p', w: 8.2677, h: 11.6929, label: 'sizeA4P' },
      { id: 'a3l', w: 16.5354, h: 11.6929, label: 'sizeA3L' },
      { id: 'letterl', w: 11, h: 8.5, label: 'sizeLetterL' },
    ]

    /* ------------------------------------------------------------------ CSS */

    const CSS_POLISH = `
/* ---- canvas: block scroller so zooming past the viewport can reach every edge */
.dshv-canvasOuter{min-width:0;overflow:hidden}
.dshv-canvasWrap{display:block;padding:0;overflow:auto;min-width:0;
  scrollbar-gutter:stable;
  background-color:var(--dshv-surface-2);
  background-position:0 0;
  background-attachment:local}
.dshv-canvasWrap::-webkit-scrollbar{width:12px;height:12px}
.dshv-canvasWrap::-webkit-scrollbar-thumb{background:var(--dshv-border-strong);border-radius:6px;border:3px solid transparent;background-clip:content-box}
.dshv-canvasInner{display:flex;align-items:center;justify-content:center;
  width:max-content;height:max-content;min-width:100%;min-height:100%;
  padding:20px;box-sizing:border-box}
.dshv-page svg{overflow:visible}
/* One continuous grid over the whole scrollable workspace.  It is inside the
   scrolling content (so it pans with the shapes) and behind the page (so it
   shows through the transparent page).  5000px is a multiple of every grid size
   we emit, which puts a cell boundary exactly on the page's SVG origin. */
.dshv-gridLayer{position:absolute;pointer-events:none;z-index:0}
.dshv-page{position:relative;z-index:1}
/* The svg sits above the grid: opaque shape fills hide the grid, empty paper
   shows it through.  Without this the grid painted OVER every node. */
.dshv-svgHost{position:relative;z-index:2}
.dshv-page{margin:0 auto;max-width:none;box-shadow:0 8px 26px rgba(0,0,0,.16);border-radius:2px;background:transparent}

/* ---- header */
.dshv-head{padding:10px 16px;background:var(--dshv-surface);border-bottom:1px solid var(--dshv-border-strong)}
.dshv-title{font-size:14px;font-weight:650;letter-spacing:.01em}
.dshv-sub{font-size:11.5px;color:var(--dshv-ink-2);margin-top:2px}
.dshv-actions{gap:8px;align-items:center}

/* ---- buttons */
.dshv-btn{height:30px;padding:0 12px;border-radius:7px;font-size:12.5px;font-weight:500;
  border-color:var(--dshv-border-strong);background:var(--dshv-paper);transition:background .12s,border-color .12s}
.dshv-btn:hover{background:var(--dshv-surface-2);border-color:var(--dshv-border-strong)}
.dshv-btn.ghost{color:var(--dshv-ink-2)}
.dshv-btn.ghost:hover{color:var(--dshv-ink)}
.dshv-btn.primary{background:var(--dshv-accent);color:#fff;font-weight:600;box-shadow:0 1px 2px rgba(0,0,0,.12)}
.dshv-btn.small{height:26px;padding:0 9px;font-size:12px}

/* ---- panes */
.dshv-left{width:246px;flex:0 0 246px;background:var(--dshv-surface);border-right:1px solid var(--dshv-border-strong)}
.dshv-right{width:308px;flex:0 0 308px;background:var(--dshv-surface);border-left:1px solid var(--dshv-border-strong)}
.dshv-section{padding:12px 14px;border-bottom:1px solid var(--dshv-border)}
.dshv-sectionTitle{font-size:10.5px;letter-spacing:.08em;color:var(--dshv-ink-2);margin-bottom:8px}
.dshv-hint{font-size:11px;color:var(--dshv-ink-2);line-height:1.5}

/* ---- tabs + list */
.dshv-tabs{gap:2px;padding:6px 6px 0;border-bottom:1px solid var(--dshv-border)}
.dshv-tab{height:26px;padding:0 6px;border-radius:6px 6px 0 0;font-size:11.5px;color:var(--dshv-ink-2)}
.dshv-tab.active{color:var(--dshv-ink);background:var(--dshv-paper);border:1px solid var(--dshv-border);border-bottom-color:transparent}
.dshv-file{padding:6px 10px;border-radius:6px;margin:2px 6px;cursor:pointer}
.dshv-file:hover{background:var(--dshv-surface-2)}
.dshv-file.active{background:var(--dshv-accent);color:#fff}
.dshv-file.active .dshv-fileMeta{color:rgba(255,255,255,.8)}

/* ---- inputs */
.dshv-input{height:28px;border-radius:6px;border-color:var(--dshv-border-strong);background:var(--dshv-paper);font-size:12.5px}
.dshv-input:focus{outline:2px solid var(--dshv-accent);outline-offset:-1px}

/* ---- zoom toolbar */
.dshv-zoom{right:16px;bottom:16px;gap:2px;padding:4px;border-radius:11px;background:var(--dshv-paper);
  border:1px solid var(--dshv-border-strong);box-shadow:0 6px 20px rgba(0,0,0,.18)}
.dshv-zbtn{min-width:32px;height:30px;border-radius:7px;font-size:15px;font-weight:600;color:var(--dshv-ink)}
.dshv-zbtn:hover{background:var(--dshv-surface-2)}
.dshv-zfit{min-width:64px;font-size:12px;font-weight:600;font-variant-numeric:tabular-nums;letter-spacing:.02em}
.dshv-zbtn.on{background:var(--dshv-accent-soft);color:var(--dshv-accent)}
.dshv-zbtn.on:hover{background:var(--dshv-accent-soft)}
.dshv-zsep{width:1px;height:16px;flex:0 0 1px;background:var(--dshv-border);margin:0 2px;align-self:center}
.dshv-zoom{border:1px solid var(--dshv-border);box-shadow:var(--dshv-shadow-1);border-radius:var(--dshv-radius-md);
  padding:3px;gap:2px;background:var(--dshv-paper)}
.dshv-zfit{min-width:48px;font-variant-numeric:tabular-nums;font-weight:600}
.dshv-toggle{width:30px;height:30px;font-size:14px;border-color:var(--dshv-border-strong);background:var(--dshv-paper)}
.dshv-toggle.on{background:var(--dshv-surface-2);color:var(--dshv-ink);border-color:var(--dshv-border-strong)}
`

    const CSS = `
.dshv-root{display:flex;flex-direction:column;width:100%;height:100%;min-height:0;background:var(--dshv-paper);color:var(--dshv-ink);outline:none;
  font-family:system-ui,-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;font-size:13px;line-height:1.45}
.dshv-head{display:flex;align-items:center;gap:10px;padding:12px 16px 10px;border-bottom:1px solid var(--dshv-border);flex:0 0 auto}
.dshv-headText{min-width:0;flex:1}
.dshv-title{font-size:15px;font-weight:600;letter-spacing:.01em;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.dshv-sub{font-size:12px;color:var(--dshv-ink-2);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.dshv-actions{display:flex;align-items:center;gap:6px;flex:0 0 auto}
.dshv-btn{display:inline-flex;align-items:center;gap:6px;height:28px;padding:0 10px;border-radius:6px;border:1px solid var(--dshv-border-strong);
  background:var(--dshv-surface);color:var(--dshv-ink);font:inherit;font-size:12px;cursor:pointer;white-space:nowrap}
.dshv-btn:hover{background:var(--dshv-surface-2)}
.dshv-btn:disabled{opacity:.5;cursor:default}
.dshv-btn.primary{background:var(--dshv-accent);border-color:transparent;color:#fff}
.dshv-btn.primary:hover{filter:brightness(1.06)}
.dshv-btn.ghost{border-color:transparent;background:transparent}
.dshv-btn.ghost:hover{background:var(--dshv-surface-2)}
.dshv-btn.danger{color:var(--dsw-alias-state-error-primary);border-color:var(--dshv-border-strong)}
.dshv-btn.small{height:24px;padding:0 8px;font-size:11px}
.dshv-body{flex:1;display:flex;min-height:0}
.dshv-pane{display:flex;flex-direction:column;min-height:0;background:var(--dshv-paper)}
.dshv-pane.dshv-left{overflow-y:auto;overflow-x:hidden}
.dshv-pane.dshv-left>*{flex:0 0 auto}
.dshv-pane.dshv-left .dshv-shapeList{flex:0 0 auto;max-height:34vh}
.dshv-pane.dshv-left .dshv-files{flex:0 0 auto}
.dshv-tabs{flex:0 0 auto;min-height:34px}
.dshv-tab{white-space:nowrap}
.dshv-left{width:238px;flex:0 0 238px;border-right:1px solid var(--dshv-border)}
.dshv-right{width:300px;flex:0 0 300px;border-left:1px solid var(--dshv-border);overflow:auto}
.dshv-center{flex:1;min-width:0;display:flex;flex-direction:column;background:var(--dshv-surface-2)}
.dshv-section{padding:10px 12px;border-bottom:1px solid var(--dshv-border)}
.dshv-sectionTitle{display:flex;align-items:center;justify-content:space-between;font-size:11px;font-weight:600;letter-spacing:.06em;
  text-transform:uppercase;color:var(--dshv-ink-2);margin-bottom:6px}
.dshv-field{display:flex;align-items:center;gap:6px;margin-bottom:6px}
.dshv-field label{flex:0 0 62px;font-size:12px;color:var(--dshv-ink-2)}
.dshv-input{flex:1;min-width:0;height:26px;padding:0 7px;border-radius:5px;border:1px solid var(--dshv-border);
  background:var(--dshv-surface);color:var(--dshv-ink);font:inherit;font-size:12px}
.dshv-input:focus{outline:none;border-color:var(--dshv-accent)}
textarea.dshv-input{width:100%;box-sizing:border-box;height:auto;min-height:74px;padding:7px 8px;resize:vertical;line-height:1.5}
.dshv-check{display:flex;align-items:center;gap:6px;font-size:12px;margin-bottom:6px;cursor:pointer}
.dshv-check input{accent-color:var(--dshv-accent)}
.dshv-miniLabel{font-size:11px;color:var(--dshv-ink-2);min-width:56px}
.dshv-warn{display:flex;align-items:center;gap:8px;margin-top:6px;font-size:12px;color:var(--dsw-alias-state-error)}
.dshv-row{display:flex;gap:6px;align-items:center}
.dshv-col{min-width:0;flex:1 1 0}
.dshv-col .dshv-input{width:100%;box-sizing:border-box}
.dshv-col{flex:1;min-width:0}
.dshv-grow{flex:1}
.dshv-hint{font-size:11px;color:var(--dshv-ink-2);line-height:1.5}
.dshv-files{overflow:auto;flex:1;min-height:0}
.dshv-file{display:flex;align-items:center;gap:8px;padding:6px 12px;cursor:pointer;border-left:2px solid transparent}
.dshv-file:hover{background:var(--dshv-surface-2)}
.dshv-file.active{border-left-color:var(--dshv-accent);background:var(--dshv-surface-2)}
.dshv-fileName{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:12px}
.dshv-fileMeta{font-size:10px;color:var(--dshv-ink-2)}
.dshv-shapeList{overflow:auto;flex:1;min-height:0}
.dshv-shapeRow{display:flex;align-items:center;gap:8px;padding:5px 12px;cursor:pointer;border-left:2px solid transparent}
.dshv-shapeRow:hover{background:var(--dshv-surface-2)}
.dshv-shapeRow.active{border-left-color:var(--dshv-accent);background:var(--dshv-surface-2)}
.dshv-shapeId{font:11px ui-monospace,Consolas,monospace;color:var(--dshv-ink-2);flex:0 0 24px}
.dshv-shapeText{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.dshv-shapeKind{font-size:10px;color:var(--dshv-ink-2);flex:0 0 auto}
.dshv-canvasOuter{position:relative;flex:1;min-height:0;min-width:0;display:flex;
  flex-direction:column;overflow:hidden}
.dshv-canvasWrap{flex:1;min-height:0;min-width:0;overflow:auto;padding:20px;display:flex;justify-content:center;align-items:center;position:relative}
.dshv-page{position:relative;background:transparent;box-shadow:0 8px 26px rgba(0,0,0,.16);border-radius:2px;max-width:100%}
.dshv-page svg{display:block;width:100%;height:auto}
.dshv-page [data-shape-id]{cursor:pointer}
.dshv-page [data-shape-id]:hover>*:first-child{stroke:var(--dshv-accent);stroke-width:.024}
.dshv-page [data-shape-id]:hover>rect[fill="transparent"]{stroke:none}
.dshv-overlay{position:absolute;inset:0;width:100%;height:100%;pointer-events:none;overflow:visible}
.dshv-empty{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;padding:40px;text-align:center;color:var(--dshv-ink-2)}
.dshv-empty h2{margin:0;font-size:16px;color:var(--dshv-ink)}
.dshv-empty p{margin:0;max-width:380px;font-size:12px;line-height:1.6}
.dshv-badge{display:inline-flex;align-items:center;gap:4px;height:18px;padding:0 6px;border-radius:9px;font-size:10px;
  background:var(--dshv-surface-2);color:var(--dshv-ink-2)}
.dshv-status{flex:0 0 auto;display:flex;align-items:center;gap:10px;padding:5px 46px 5px 14px;border-top:1px solid var(--dshv-border);
  font-size:11px;color:var(--dshv-ink-2);background:var(--dshv-paper);min-height:28px}
.dshv-root > .dshv-status{padding-right:84px}
.dshv-floatBody > .dshv-root > .dshv-status{padding-right:28px}
.dshv-status .err{color:var(--dsw-alias-state-error-primary)}
.dshv-status .dshv-statusText{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.dshv-status .dshv-ver{font-size:10.5px;color:var(--dshv-ink-2);opacity:.75}
.dshv-status .ok{color:var(--dsw-alias-state-success-primary)}
.dshv-spinner{width:11px;height:11px;border-radius:50%;border:2px solid var(--dshv-border-strong);border-top-color:var(--dshv-accent);
  animation:dshv-spin .8s linear infinite;display:inline-block}
@keyframes dshv-spin{to{transform:rotate(360deg)}}
.dshv-overlayDialog{position:absolute;inset:0;background:rgba(9,11,16,.42);backdrop-filter:blur(2px);display:flex;align-items:center;justify-content:center;z-index:20}
.dshv-dialog{width:420px;max-width:calc(100% - 40px);background:var(--dshv-paper);border:1px solid var(--dshv-border-strong);
  border-radius:12px;box-shadow:0 20px 48px rgba(15,23,42,.22),0 4px 12px rgba(15,23,42,.08);padding:18px 20px}
.dshv-dialog h3{margin:0 0 12px;font-size:14px}
.dshv-dialog .dshv-field label{flex-basis:76px}
.dshv-dialogActions{display:flex;justify-content:flex-end;gap:8px;margin-top:14px}
.dshv-swatch{width:26px;height:24px;padding:0;border:1px solid var(--dshv-border);border-radius:5px;background:none;cursor:pointer}
.dshv-propRow{display:flex;gap:6px;align-items:center;margin-bottom:5px}
.dshv-propName{flex:0 0 96px;font-size:11px;color:var(--dshv-ink-2);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.dshv-tabs{display:flex;gap:2px;padding:8px 10px 0;border-bottom:1px solid var(--dshv-border)}
.dshv-tab{flex:1;height:26px;border:none;border-bottom:2px solid transparent;background:none;color:var(--dshv-ink-2);
  font:inherit;font-size:12px;cursor:pointer}
.dshv-tab.active{color:var(--dshv-ink);border-bottom-color:var(--dshv-accent)}
`

    /* -------------------------------------------------------------- widgets */

    function Btn(props) {
      const { variant, small, children, ...rest } = props
      const cls = ['dshv-btn']
      if (variant) cls.push(variant)
      if (small) cls.push('small')
      return h('button', { type: 'button', ...rest, className: cls.join(' ') }, children)
    }

    function Field(props) {
      const { label, children } = props
      return h('div', { className: 'dshv-field' }, h('label', null, label), children)
    }

    /** Number input that only commits on blur / Enter. */
    function NumberField({ label, value, onCommit, step = 0.05, hideLabel = false }) {
      const [draft, setDraft] = useState(fmtInches(value))
      const [focused, setFocused] = useState(false)
      useEffect(() => {
        if (!focused) setDraft(fmtInches(value))
      }, [value, focused])
      const commit = () => {
        const raw = String(draft).trim().replace(',', '.')
        const n = Number(raw)
        if (raw === '' || !Number.isFinite(n)) {
          setDraft(fmtInches(value))
          return
        }
        if (fmtInches(n) !== fmtInches(value)) onCommit(n)
        else setDraft(fmtInches(n))
      }
      return h('div', { className: 'dshv-col' },
        hideLabel ? null : h('div', { className: 'dshv-colLabel' }, label),
        h('input', {
          className: 'dshv-input',
          type: 'number',
          step,
          value: draft,
          onChange: (e) => setDraft(e.target.value),
          onFocus: () => setFocused(true),
          onBlur: () => { setFocused(false); commit() },
          onKeyDown: (e) => { if (e.key === 'Enter') e.currentTarget.blur() },
        }))
    }

    const COLOR_PRESETS = ['#FFFFFF', '#EAF2FF', '#E8F8F0', '#FFF4E5', '#FDECEC', '#F3EEFF', '#2F6FBF', '#404040']

    function ColorField({ label, value, onCommit }) {
      const hex = /^#[0-9a-fA-F]{6}$/.test(String(value ?? '')) ? String(value) : '#FFFFFF'
      const [draft, setDraft] = useState(hex)
      const timer = useRef(null)
      useEffect(() => { setDraft(hex) }, [hex])
      const change = (next) => {
        setDraft(next)
        if (timer.current) clearTimeout(timer.current)
        timer.current = setTimeout(() => onCommit(next), 250)
      }
      useEffect(() => () => { if (timer.current) clearTimeout(timer.current) }, [])
      const pickerHex = /^#[0-9a-fA-F]{6}$/.test(draft) ? draft : hex
      return h('div', { className: 'dshv-colorGroup' },
        h(Field, { label },
          h('input', { className: 'dshv-swatch', type: 'color', value: pickerHex, onChange: (e) => change(e.target.value) }),
          h('input', {
            className: 'dshv-input',
            value: draft,
            onChange: (e) => {
              const next = e.target.value
              setDraft(next)
              if (/^#[0-9a-fA-F]{6}$/.test(next)) change(next)
            },
            onBlur: () => { if (!/^#[0-9a-fA-F]{6}$/.test(draft)) setDraft(hex) },
          })),
        h('div', { className: 'dshv-swatches' },
          COLOR_PRESETS.map((preset) => h('button', {
            key: preset,
            type: 'button',
            title: preset,
            className: 'dshv-swatchDot' + (hex.toUpperCase() === preset ? ' on' : ''),
            style: { backgroundColor: preset },
            onClick: () => { setDraft(preset); onCommit(preset) },
          }))))
    }

    function Icon(props) {
      const { size = 16 } = props
      return h('svg', {
        width: size,
        height: size,
        viewBox: '0 0 24 24',
        fill: 'none',
        stroke: 'currentColor',
        strokeWidth: 1.7,
        strokeLinejoin: 'round',
        strokeLinecap: 'round',
        'aria-hidden': 'true',
      },
      h('rect', { x: 3.2, y: 3.2, width: 7.6, height: 5.6, rx: 1.2 }),
      h('rect', { x: 13.2, y: 15.2, width: 7.6, height: 5.6, rx: 1.2 }),
      h('path', { d: 'M7 8.8v3.8h10v2.6' }),
      h('path', { d: 'M15.1 13.3L17 15.2l1.9-1.9' }))
    }

    function VisioIcon({ size }) {
      return h('span', { style: { display: 'inline-flex' } }, h(Icon, { size: size ?? 16 }))
    }

  /* ----------------------------------------------------------------- panel */

    function withSelection(svg, shape, pageHeight, opts) {
      let extra = ''
      if (svg && opts && opts.showIds && Array.isArray(opts.shapes)) {
        for (const s of opts.shapes) {
          if (!s || !s.bbox) continue
          let bx, by
          if ((s.connector || s.line) && s.points && s.points.length >= 2) {
            const mid = s.points[Math.floor(s.points.length / 2)]
            const prev = s.points[Math.floor(s.points.length / 2) - 1]
            bx = (mid[0] + prev[0]) / 2
            by = pageHeight - (mid[1] + prev[1]) / 2
          } else {
            bx = s.bbox.x + 0.04
            by = pageHeight - s.bbox.y - s.bbox.h + 0.04
          }
          const tag = '#' + s.id
          const pw = Math.max(0.28, 0.10 + tag.length * 0.08)
          extra += '<g pointer-events="none">'
            + '<rect x="' + bx.toFixed(4) + '" y="' + by.toFixed(4) + '" width="' + pw.toFixed(4) + '" height="0.21" rx="0.06"'
            + ' fill="#1E293B" fill-opacity="0.86" stroke="#FFFFFF" stroke-width="0.015"/>'
            + '<text x="' + (bx + pw / 2).toFixed(4) + '" y="' + (by + 0.145).toFixed(4) + '"'
            + ' font-size="0.125" font-weight="600" font-family="ui-monospace,Consolas,monospace"'
            + ' fill="#FFFFFF" text-anchor="middle">' + tag + '</text></g>'
        }
      }
      const appendOverlay = (baseSvg, snippet) => {
        const idx = baseSvg.lastIndexOf('</svg>')
        return idx < 0 ? baseSvg : baseSvg.slice(0, idx) + snippet + baseSvg.slice(idx)
      }
      const inject = (snippet) => appendOverlay(svg, snippet + extra)
      // A line is a 1-D shape: it gets two end dots and nothing else.  Drawing the
      // usual dashed box plus eight scale handles around it was the giveaway that a
      // line was being treated as a rectangle with a diagonal inside.
      if (svg && shape && shape.line && shape.bbox) {
        const pts = (shape.points && shape.points.length >= 2) ? shape.points
          : [[shape.bbox.x, shape.bbox.y], [shape.bbox.x + shape.bbox.w, shape.bbox.y + shape.bbox.h]]
        const [ax, ay] = pts[0]
        const [bx, by] = pts[pts.length - 1]
        let handles = ''
        handles += '<line x1="' + ax + '" y1="' + (pageHeight - ay) + '" x2="' + bx + '" y2="' + (pageHeight - by) + '"'
          + ' stroke="transparent" stroke-width="14" vector-effect="non-scaling-stroke"'
          + ' data-line-body="' + shape.id + '" style="cursor:move" pointer-events="stroke"/>'
        for (const [tag, pt] of [['start', [ax, ay]], ['end', [bx, by]]]) {
          handles += '<g data-line-end="' + shape.id + '" data-end="' + tag + '" style="cursor:crosshair">'
            + '<circle cx="' + pt[0] + '" cy="' + (pageHeight - pt[1]) + '" r="0.1"'
            + ' fill="#2F6FBF" fill-opacity="0.95" stroke="#FFFFFF" stroke-width="2"'
            + ' vector-effect="non-scaling-stroke"/></g>'
        }
        // a short tick at the middle so a selected line is obvious
        handles += '<circle cx="' + ((ax + bx) / 2) + '" cy="' + (pageHeight - (ay + by) / 2) + '" r="0.05"'
          + ' fill="#2F6FBF" fill-opacity="0.6" pointer-events="none"/>'
        return inject(handles)
      }
      // Connector bounding boxes span their endpoints; a box around them would
      // cover half the page.  They get a stroke highlight instead (see CSS).
      if (svg && shape && shape.connector && shape.bbox) {
        // one handle per run, drawn at the run's middle: dragging it slides that run
        const pts = (shape.points && shape.points.length >= 2)
          ? shape.points
          : [[shape.bbox.x, shape.bbox.y], [shape.bbox.x + shape.bbox.w, shape.bbox.y + shape.bbox.h]]
        let handles = ''
        // a fat invisible band over the whole line: grabbing the line itself moves the
        // whole run, which is what people try first
        let band = ''
        for (let i = 0; i < pts.length - 1; i += 1) {
          const [ax, ay] = pts[i]
          const [bx, by] = pts[i + 1]
          band += '<line x1="' + ax + '" y1="' + (pageHeight - ay) + '" x2="' + bx + '" y2="' + (pageHeight - by) + '"'
            + ' stroke="transparent" stroke-width="14" vector-effect="non-scaling-stroke"'
            + ' data-route-band="' + shape.id + '" data-seg="' + i + '"'
            // pointer-events must be an attribute, not a CSS property: a style= rule
            // with a transparent stroke would otherwise make the band invisible to
            // hit-testing, and the line itself could not be grabbed.
            + ' style="cursor:move" pointer-events="stroke"/>'
        }
        handles += band
        // the two ends: dragging one re-glues that end to the nearest shape
        for (const [tag, idx] of [['start', 0], ['end', pts.length - 1]]) {
          const [ex, ey] = pts[idx]
          // an end handle must stay visible at any zoom, so its outline is drawn in
          // screen pixels and it is bigger than the segment dots
          // A connector end is a point, not a box: a round dot says "grab me and
          // drop me on a port", a square reads like a shape handle.
          handles += '<g data-route-end="' + shape.id + '" data-end="' + tag + '" style="cursor:pointer">'
            + '<circle cx="' + ex + '" cy="' + (pageHeight - ey) + '" r="0.115"'
            + ' fill="#E5484D" fill-opacity="0.95" stroke="#FFFFFF" stroke-width="2"'
            + ' vector-effect="non-scaling-stroke"/></g>'
        }
        for (let i = 0; i < pts.length - 1; i += 1) {
          const [ax, ay] = pts[i]
          const [bx, by] = pts[i + 1]
          const run = Math.hypot(bx - ax, by - ay)
          const interior = i > 0 && i < pts.length - 2
          // Interior segments have no red end handles, so every movable interior run
          // gets a handle down to 0.10in; end runs only hide below 0.32in to stay clear
          // of the red endpoint dot.
          if (run < (interior ? 0.10 : 0.32)) continue
          const mx = (ax + bx) / 2
          const my = (ay + by) / 2
          const vertical = Math.abs(bx - ax) < Math.abs(by - ay)
          const radius = run < 0.35 ? '0.085' : '0.105'
          handles += '<g data-route-handle="' + shape.id + '" data-seg="' + i + '"'
            + ' data-axis="' + (vertical ? 'x' : 'y') + '" style="cursor:' + (vertical ? 'ew-resize' : 'ns-resize') + '">'
            + '<circle cx="' + mx + '" cy="' + (pageHeight - my) + '" r="' + radius + '"'
            + ' fill="#2F6FBF" fill-opacity="0.9" stroke="#FFFFFF" stroke-width="2"'
            + ' vector-effect="non-scaling-stroke"/></g>'
        }
        // must go *inside* the svg element, otherwise the browser never renders it
        return inject(handles)
      }
      if (!svg || !shape || !shape.bbox || shape.connector) return extra ? appendOverlay(svg, extra) : svg
      const box = shape.bbox
      const rect = '<rect x="' + box.x + '" y="' + (pageHeight - box.y - box.h).toFixed(4)
        + '" width="' + box.w + '" height="' + box.h
        + '" fill="none" stroke="#2F6FBF" stroke-width="1.6" vector-effect="non-scaling-stroke"'
        + ' stroke-dasharray="5 3" pointer-events="none"/>'
      // Guide arrows on the four sides: click = connect to an aligned neighbour,
      // or duplicate in that direction when nothing is there yet.
      const cx = box.x + box.w / 2
      const cy = box.y + box.h / 2
      const top = pageHeight - box.y - box.h
      const gap = 0.30
      const arm = 0.30
      const guides = [
        { dir: 'left', x: box.x - gap, y: top + box.h / 2, dx: -arm, dy: 0 },
        { dir: 'right', x: box.x + box.w + gap, y: top + box.h / 2, dx: arm, dy: 0 },
        { dir: 'up', x: cx, y: top - gap, dx: 0, dy: -arm },
        { dir: 'down', x: cx, y: top + box.h + gap, dx: 0, dy: arm },
      ].map((g) => {
        const tip = 'M ' + g.x + ' ' + g.y + ' L ' + (g.x - g.dx) + ' ' + (g.y - g.dy)
        const a = 'M ' + g.x + ' ' + g.y + ' L ' + (g.x - g.dx * 0.45 - g.dy * 0.32) + ' ' + (g.y - g.dy * 0.45 - g.dx * 0.32)
        const b = 'M ' + g.x + ' ' + g.y + ' L ' + (g.x - g.dx * 0.45 + g.dy * 0.32) + ' ' + (g.y - g.dy * 0.45 + g.dx * 0.32)
        return '<g data-guide="' + g.dir + '" data-guide-shape="' + shape.id + '" style="cursor:pointer">'
          + '<circle cx="' + g.x + '" cy="' + g.y + '" r="0.16" fill="#FFFFFF" fill-opacity="0.9" stroke="#8A94A6" stroke-width="1" vector-effect="non-scaling-stroke"/>'
          + '<path d="' + tip + '" stroke="#8A94A6" stroke-width="1.4" vector-effect="non-scaling-stroke" fill="none"/>'
          + '<path d="' + a + '" stroke="#8A94A6" stroke-width="1.2" vector-effect="non-scaling-stroke" fill="none"/>'
          + '<path d="' + b + '" stroke="#8A94A6" stroke-width="1.2" vector-effect="non-scaling-stroke" fill="none"/>'
          + '</g>'
      }).join('')
      // Eight scale handles plus one rotate handle: without them a shape could only
      // be moved and resized through the numeric fields on the right.
      const midX = box.x + box.w / 2
      const midY = top + box.h / 2
      const corner = (dir, hx, hy, cursor) => '<g data-resize="' + shape.id + ':' + dir + '" style="cursor:' + cursor + '">'
        + '<rect x="' + (hx - 0.05) + '" y="' + (hy - 0.05) + '" width="0.1" height="0.1"'
        + ' fill="#FFFFFF" stroke="#2F6FBF" stroke-width="1.5" vector-effect="non-scaling-stroke"/></g>'
      const handles = [
        corner('nw', box.x, top, 'nwse-resize'),
        corner('n', midX, top, 'ns-resize'),
        corner('ne', box.x + box.w, top, 'nesw-resize'),
        corner('w', box.x, midY, 'ew-resize'),
        corner('e', box.x + box.w, midY, 'ew-resize'),
        corner('sw', box.x, top + box.h, 'nesw-resize'),
        corner('s', midX, top + box.h, 'ns-resize'),
        corner('se', box.x + box.w, top + box.h, 'nwse-resize'),
        // rotate handle hangs off the top edge, on a short stem
        '<line x1="' + midX + '" y1="' + (top - 0.06) + '" x2="' + midX + '" y2="' + (top - 0.56) + '"'
        + ' stroke="#2F6FBF" stroke-width="1" vector-effect="non-scaling-stroke" pointer-events="none"/>',
        '<g data-rotate="' + shape.id + '" style="cursor:grab">'
        + '<circle cx="' + midX + '" cy="' + (top - 0.62) + '" r="0.085" fill="#FFFFFF"'
        + ' stroke="#2F6FBF" stroke-width="1.5" vector-effect="non-scaling-stroke"/></g>',
      ].join('')
      // Draw the overlay OUTSIDE the shape's own group and apply the rotation
      // ourselves.  Appending it inside the group looked right only while the
      // group actually carried the transform: for a rotated ellipse the dashed
      // box stayed on the unrotated bbox and the handles sat off the shape.
      const ang = Number(shape.angle) || 0
      const gcx = box.x + box.w / 2
      const gcy = pageHeight - (box.y + box.h / 2)
      const open = ang ? '<g transform="rotate(' + (-ang).toFixed(4) + ' ' + gcx.toFixed(4) + ' ' + gcy.toFixed(4) + ')">' : '<g>'
      return inject(open + rect + guides + handles + '</g>')
    }

    const LAST_DOC = 'dshv:lastDoc'

    const KIND_PATHS = {
      rect: h('rect', { x: 2, y: 3, width: 20, height: 10 }),
      roundrect: h('rect', { x: 2, y: 3, width: 20, height: 10, rx: 2.2, ry: 2.2 }),
      terminator: h('rect', { x: 2, y: 3, width: 20, height: 10, rx: 5, ry: 5 }),
      ellipse: h('ellipse', { cx: 12, cy: 8, rx: 10, ry: 5 }),
      diamond: h('polygon', { points: '12,2.5 22,8 12,13.5 2,8' }),
      triangle: h('polygon', { points: '12,2.5 21,13.5 3,13.5' }),
      parallelogram: h('polygon', { points: '2,3 18,3 22,13 6,13' }),
      trapezoid: h('polygon', { points: '6,3 18,3 22,13 2,13' }),
      hexagon: h('polygon', { points: '7,3 17,3 22,8 17,13 7,13 2,8' }),
      chevron: h('polygon', { points: '2,3 18,3 22,8 18,13 2,13 6,8' }),
      arrow_right: h('polygon', { points: '2,5.5 14,5.5 14,3 22,8 14,13 14,10.5 2,10.5' }),
      arrow_left: h('polygon', { points: '22,5.5 10,5.5 10,3 2,8 10,13 10,10.5 22,10.5' }),
      arrow_up: h('polygon', { points: '9,14.5 9,7 6,7 12,1.5 18,7 15,7 15,14.5' }),
      arrow_down: h('polygon', { points: '9,1.5 9,9 6,9 12,14.5 18,9 15,9 15,1.5' }),
      text: h('path', { d: 'M6.5 3.5h11M12 3.5v9.5' }),
      line: h('line', { x1: 4, y1: 13, x2: 20, y2: 3 }),
    }

    function KindIcon({ kind }) {
      return h('svg', {
        width: 22,
        height: 15,
        viewBox: '0 0 24 16',
        fill: 'none',
        stroke: 'currentColor',
        strokeWidth: 1.5,
        strokeLinejoin: 'round',
        strokeLinecap: 'round',
        'aria-hidden': 'true',
      }, KIND_PATHS[kind] || KIND_PATHS.rect)
    }

    const SHAPE_KINDS = [
      { kind: 'rect', glyph: '\u25AD', zh: '矩形', en: 'Process' },
      { kind: 'roundrect', glyph: '\u25A2', zh: '圆角', en: 'Rounded' },
      { kind: 'terminator', glyph: '\u2B2D', zh: '端点', en: 'Terminator' },
      { kind: 'ellipse', glyph: '\u25CB', zh: '椭圆', en: 'Ellipse' },
      { kind: 'diamond', glyph: '\u25C7', zh: '判定', en: 'Decision' },
      { kind: 'triangle', glyph: '\u25B3', zh: '三角', en: 'Triangle' },
      { kind: 'parallelogram', glyph: '\u25B1', zh: '数据', en: 'Data' },
      { kind: 'trapezoid', glyph: '\u23E2', zh: '梯形', en: 'Trapezoid' },
      { kind: 'hexagon', glyph: '\u2B21', zh: '六边形', en: 'Hexagon' },
      { kind: 'chevron', glyph: '\u276F', zh: '燕尾', en: 'Chevron' },
      { kind: 'arrow_right', glyph: '\u2794', zh: '右箭头', en: 'Arrow right' },
      { kind: 'arrow_left', glyph: '\u2B05', zh: '左箭头', en: 'Arrow left' },
      { kind: 'arrow_up', glyph: '\u2B06', zh: '上箭头', en: 'Arrow up' },
      { kind: 'arrow_down', glyph: '\u2B07', zh: '下箭头', en: 'Arrow down' },
      { kind: 'text', glyph: 'T', zh: '文本', en: 'Text' },
      { kind: 'line', glyph: '\u2571', zh: '直线', en: 'Line' },
    ]

    // The first-run card and the "?" dialog render the same four steps; one list
    // of translation keys means the two can never drift apart.
    const GUIDE_STEPS = [
      { title: 'guideStep1', body: 'guideStep1Body' },
      { title: 'guideStep2', body: 'guideStep2Body' },
      { title: 'guideStep3', body: 'guideStep3Body' },
      { title: 'guideStep4', body: 'guideStep4Body' },
    ]

    //: The guided tour: same four steps, each pointing at the control it talks
    //: about (data-tour attributes in the panel markup).
    const TOUR_STEPS = [
      { target: 'folder', title: 'guideStep1', body: 'guideStep1Body' },
      { target: 'files', title: 'guideStep2', body: 'guideStep2Body' },
      { target: 'canvas', title: 'guideStep3', body: 'guideStep3Body' },
      { target: 'agent', title: 'guideStep4', body: 'guideStep4Body' },
    ]

    /* ---------------------------------------------------------------- panel */

    function VisioPanel(props) {
      const { t, pickFolder } = props
      const [config, setConfig] = useState(null)
      const [configError, setConfigError] = useState('')
      const [folder, setFolder] = useState(() => store.get(FOLDER_KEY))
      const [folderDraft, setFolderDraft] = useState('')
      const [files, setFiles] = useState([])
      const [filesBusy, setFilesBusy] = useState(false)
      const [filesError, setFilesError] = useState('')
      // Whether the agent-side visio tool is enabled (host-side switch).
      const [agentOn, setAgentOn] = useState(true)
      const [agentLinked, setAgentLinked] = useState(false)
      const [doc, setDoc] = useState(null)
      // Tabs, like an editor: one per open drawing; `doc` is the active one.
      const [tabs, setTabs] = useState(() => {
        const saved = store.json(TABS_KEY)
        return Array.isArray(saved) ? saved.filter((tab) => tab && typeof tab.path === 'string') : []
      })
      const [activePath, setActivePath] = useState(() => store.get(TABS_ACTIVE, ''))
      const [selected, setSelected] = useState(null)
      const [busy, setBusy] = useState(false)
      const [error, setError] = useState('')
      const [notice, setNotice] = useState('')
      const [tab, setTab] = useState('shapes')
      const [showGrid, setShowGrid] = useState(true)
      const [stencilOpen, setStencilOpen] = useState(false)
      const [createOpen, setCreateOpen] = useState(false)
      const [guideOpen, setGuideOpen] = useState(false)
      // -1 = tour closed; otherwise the index into TOUR_STEPS.
      const [tourStep, setTourStep] = useState(-1)
      const [tourBox, setTourBox] = useState(null)
      // The onboarding card shows until the user dismisses it once (per browser).
      const [guideSeen, setGuideSeen] = useState(() => store.get(GUIDE_KEY) === 'done')
      // Follow mode: the panel mirrors the agent's workspace instead of a folder
      // the user picked once and forgot about.
      const [followWorkspace, setFollowWorkspace] = useState(() => store.get(FOLLOW_KEY, '1') !== '0')
      const setFollow = useCallback((next) => {
        setFollowWorkspace(next)
        store.set(FOLLOW_KEY, next ? '1' : '0')
      }, [])
      const dismissGuide = () => { store.set(GUIDE_KEY, 'done'); setGuideSeen(true) }
      const goTourStep = (nextStep) => {
        if (nextStep === 0 || nextStep === 1) setTreeOpen(true)
        if (nextStep === 1) setTab('files')
        setTourStep(nextStep)
      }
      const startTour = () => { setGuideOpen(false); goTourStep(0) }
      const finishTour = () => { store.set(GUIDE_KEY, 'done'); setGuideSeen(true); setTourStep(-1) }
      const tourNext = () => { if (tourStep >= TOUR_STEPS.length - 1) finishTour(); else goTourStep(tourStep + 1) }

      // Spotlight geometry: the target is measured against the panel root, so the
      // hole and the tooltip stay glued to it when the sidebar is resized.
      useEffect(() => {
        if (tourStep < 0) { setTourBox(null); return undefined }
        const measure = () => {
          const root = rootRef.current
          const node = root && root.querySelector(`[data-tour="${TOUR_STEPS[tourStep].target}"]`)
          if (!root || !node) { setTourBox(null); return }
          const box = node.getBoundingClientRect()
          const base = root.getBoundingClientRect()
          setTourBox({
            left: box.left - base.left, top: box.top - base.top,
            width: box.width, height: box.height,
            panelWidth: base.width, panelHeight: base.height,
          })
        }
        measure()
        window.addEventListener('resize', measure)
        const timer = window.setInterval(measure, 500)
        return () => { window.removeEventListener('resize', measure); window.clearInterval(timer) }
      }, [tourStep])
      const [treeOpen, setTreeOpen] = useState(true)
      const [inspectorOpen, setInspectorOpen] = useState(true)
      const [pane, setPane] = useState({ w: 0, h: 0 })
      const isZh = t('lang') === 'zh'
      const [stencilPath, setStencilPath] = useState('')
      const [stencilFile, setStencilFile] = useState('')
      const [stencilMasters, setStencilMasters] = useState([])
      const [stencilError, setStencilError] = useState('')
      const [zoom, setZoom] = useState(null)
      const [tool, setTool] = useState('select')
      const [linkFrom, setLinkFrom] = useState(null)
      const [moreOpen, setMoreOpen] = useState(false)
      const [hoveredId, setHoveredId] = useState(null)
      const [showIds, setShowIds] = useState(false)
      const [shapeFilter, setShapeFilter] = useState('')
      const [pythonSetupBusy, setPythonSetupBusy] = useState(false)
      const [pythonSetupMsg, setPythonSetupMsg] = useState('')
      const [cmdCopied, setCmdCopied] = useState(false)
      useEffect(() => {
        if (!moreOpen) return undefined
        const close = (e) => {
          if (e.target instanceof Element && e.target.closest('.dshv-moreWrap')) return
          setMoreOpen(false)
        }
        window.addEventListener('pointerdown', close)
        return () => window.removeEventListener('pointerdown', close)
      }, [moreOpen])
      useEffect(() => {
        const page = pageRef.current
        const svgEl = page && page.querySelector ? page.querySelector('svg') : null
        if (!svgEl) return
        const prev = svgEl.querySelector('#dshv-hover-badge')
        if (prev) prev.remove()
        if (!hoveredId || !doc) return
        const item = (doc.shapes || []).find((s) => s.id === hoveredId)
        if (!item || !item.bbox) return
        const H = doc.pageSize ? doc.pageSize.h : 0
        const ns = 'http://www.w3.org/2000/svg'
        const g = document.createElementNS(ns, 'g')
        g.setAttribute('id', 'dshv-hover-badge')
        g.setAttribute('pointer-events', 'none')
        let bx, by
        if ((item.connector || item.line) && item.points && item.points.length >= 2) {
          const pl = document.createElementNS(ns, 'polyline')
          pl.setAttribute('points', item.points.map((pt) => `${pt[0].toFixed(4)},${(H - pt[1]).toFixed(4)}`).join(' '))
          pl.setAttribute('fill', 'none')
          pl.setAttribute('stroke', '#4176E6')
          pl.setAttribute('stroke-width', '5')
          pl.setAttribute('stroke-opacity', '0.28')
          pl.setAttribute('vector-effect', 'non-scaling-stroke')
          g.appendChild(pl)
          const idx = Math.floor(item.points.length / 2)
          const a = item.points[idx - 1], b = item.points[idx]
          bx = (a[0] + b[0]) / 2
          by = H - (a[1] + b[1]) / 2 - 0.12
        } else {
          const bb = item.bbox
          const ang = Number(item.angle) || 0
          const boxG = document.createElementNS(ns, 'g')
          if (ang) {
            const cx = bb.x + bb.w / 2, cy = H - (bb.y + bb.h / 2)
            boxG.setAttribute('transform', `rotate(${(-ang).toFixed(4)} ${cx.toFixed(4)} ${cy.toFixed(4)})`)
          }
          const r = document.createElementNS(ns, 'rect')
          r.setAttribute('x', (bb.x - 0.04).toFixed(4))
          r.setAttribute('y', (H - bb.y - bb.h - 0.04).toFixed(4))
          r.setAttribute('width', (bb.w + 0.08).toFixed(4))
          r.setAttribute('height', (bb.h + 0.08).toFixed(4))
          r.setAttribute('rx', '0.06')
          r.setAttribute('fill', '#4176E6')
          r.setAttribute('fill-opacity', '0.08')
          r.setAttribute('stroke', '#4176E6')
          r.setAttribute('stroke-width', '2')
          r.setAttribute('vector-effect', 'non-scaling-stroke')
          boxG.appendChild(r)
          g.appendChild(boxG)
          bx = bb.x
          by = H - bb.y - bb.h - 0.26
        }
        const tag = '#' + item.id
        const pw = Math.max(0.32, 0.12 + tag.length * 0.085)
        const pill = document.createElementNS(ns, 'rect')
        pill.setAttribute('x', bx.toFixed(4))
        pill.setAttribute('y', by.toFixed(4))
        pill.setAttribute('width', pw.toFixed(4))
        pill.setAttribute('height', '0.22')
        pill.setAttribute('rx', '0.07')
        pill.setAttribute('fill', '#4176E6')
        const txt = document.createElementNS(ns, 'text')
        txt.setAttribute('x', (bx + pw / 2).toFixed(4))
        txt.setAttribute('y', (by + 0.15).toFixed(4))
        txt.setAttribute('font-size', '0.13')
        txt.setAttribute('font-weight', '600')
        txt.setAttribute('font-family', 'ui-monospace,Consolas,monospace')
        txt.setAttribute('fill', '#FFFFFF')
        txt.setAttribute('text-anchor', 'middle')
        txt.textContent = tag
        g.appendChild(pill)
        g.appendChild(txt)
        svgEl.appendChild(g)
      }, [hoveredId, doc])
      const toolRef = useRef('select')
      toolRef.current = tool
      const pageRef = useRef(null)
      const panRef = useRef(null)
      const tipRef = useRef(null)
      const rootRef = useRef(null)
      const canvasBox = useRef(null)
      useEffect(() => {
        // Measure the outer frame, never the scroller: its content box shrinks
        // when a scrollbar appears, which would feed back into the fit size.
        const node = canvasBox.current && (canvasBox.current.parentElement || canvasBox.current)
        if (!node || typeof ResizeObserver === 'undefined') return undefined
        const observer = new ResizeObserver((entries) => {
          const rect = entries[0].contentRect
          const w = Math.round(rect.width)
          const h = Math.round(rect.height)
          // A scrollbar appearing/disappearing must not re-fit the page, or the
          // layout oscillates: fit -> overflow -> scrollbar -> smaller fit -> ...
          setPane((prev) => (Math.abs(prev.w - w) < 2 && Math.abs(prev.h - h) < 2 ? prev : { w, h }))
        })
        observer.observe(node)
        return () => observer.disconnect()
      }, [doc])

      useEffect(() => {
        const wrap = canvasBox.current
        if (!wrap) return undefined
        const onWheel = (event) => {
          const hand = toolRef.current === 'hand'
          if (!event.ctrlKey && !event.metaKey && !hand) return
          event.preventDefault()
          const page = pageRef.current
          const before = page ? page.getBoundingClientRect() : null
          const fx = before && before.width ? (event.clientX - before.left) / before.width : 0.5
          const fy = before && before.height ? (event.clientY - before.top) / before.height : 0.5
          setZoom((value) => {
            const base = value ?? 1
            const next = Math.min(8, Math.max(0.15, base * (event.deltaY > 0 ? 0.9 : 1.1)))
            return Math.round(next * 1000) / 1000
          })
          if (before) {
            requestAnimationFrame(() => {
              const after = pageRef.current
              if (!after) return
              const rect = after.getBoundingClientRect()
              wrap.scrollLeft += rect.left + fx * rect.width - event.clientX
              wrap.scrollTop += rect.top + fy * rect.height - event.clientY
            })
          }
        }
        wrap.addEventListener('wheel', onWheel, { passive: false })
        return () => wrap.removeEventListener('wheel', onWheel)
      }, [doc])
      const seqRef = useRef(0)
      const docRef = useRef(null)
      const selectedRef = useRef(null)
      useEffect(() => { docRef.current = doc }, [doc])
      useEffect(() => { selectedRef.current = selected }, [selected])
      const folderRef = useRef(folder)
      useEffect(() => { folderRef.current = folder }, [folder])

      /* ---- commands: every edit is one bridge call, then a state refresh ---- */

      const runOp = useCallback(async (payload, options = {}) => {
        const seq = ++seqRef.current
        if (!options.quiet) setBusy(true)
        setError('')
        try {
        const state = await postJson(`${ROUTE}/op`, payload)
          if (seq !== seqRef.current) return null
          if (options.light && state && state.svg === undefined) {
            setDoc((prev) => (prev ? {
              ...prev,
              mtime: state.mtime ?? prev.mtime,
              canUndo: state.canUndo ?? prev.canUndo,
              canRedo: state.canRedo ?? prev.canRedo,
              saved: true,
            } : prev))
            setNotice(state.notice || '')
            return state
          }
          setDoc(state)
          setNotice(state.notice || options.notice || '')
          if (state.detail) setSelected(state.detail.id)
          else if (payload.action === 'delete') setSelected(null)
          return state
        } catch (err) {
          if (seq === seqRef.current && !options.rethrow) setError(err instanceof Error ? err.message : String(err))
          if (options.rethrow) throw err
          return null
        } finally {
          if (seq === seqRef.current) setBusy(false)
        }
      }, [])

      const undoTo = useCallback((action) => {
        const current = docRef.current
        if (!current) return
        runOp({ action, path: current.path, page: current.page })
      }, [runOp])

      // Ctrl+D / the inspector's copy button: duplicate in place, glued.
      const duplicateSelection = useCallback(async () => {
        const current = docRef.current
        const id = selectedRef.current
        if (!current) return
        if (!id) {
          setNotice(t('selectShape'))
          return
        }
        await runOp({
          action: 'duplicate', path: current.path, page: current.page,
          shape_id: id, direction: 'right', connect: true,
        })
      }, [runOp, t])

      const endDirection = useCallback((end, direction) => {
        const current = docRef.current
        if (!current || !selectedRef.current) return
        runOp({ action: 'set_end_direction', path: current.path, page: current.page,
          shape_id: selectedRef.current, end, direction })
      }, [runOp])


      const loadFolder = useCallback(async (target) => {
        if (!target) return
        setFilesBusy(true)
        setFilesError('')
        try {
          // grant: the user picked this folder in the panel, so it is a write stop too.
          const result = await postJson(`${ROUTE}/op`, { action: 'list', dir: target, grant: true })
          const listed = result.files || []
          setFiles(listed)
          const next = result.dir || target
          // The listing is the truth for files inside this folder: a tab whose
          // file is gone (moved, deleted, another machine) would only fail later.
          const available = new Set(listed.map((file) => file.path))
          setTabs((list) => {
            const kept = list.filter((tab) => {
              const cut = Math.max(tab.path.lastIndexOf('\\'), tab.path.lastIndexOf('/'))
              const parent = cut > 0 ? tab.path.slice(0, cut) : tab.path
              return parent.toLowerCase() !== next.replace(/[\\/]+$/, '').toLowerCase() || available.has(tab.path)
            })
            if (kept.length !== list.length) store.set(TABS_KEY, JSON.stringify(kept))
            return kept
          })
          setFolder(next)
          setFolderDraft(next)
          store.set(FOLDER_KEY, next)
        } catch (err) {
          const message = err instanceof Error ? err.message : String(err)
          setFiles([])
          setFilesError(/folder not found/i.test(message) ? t('folderMissing') : message)
        } finally {
          setFilesBusy(false)
        }
      }, [t])

      useEffect(() => {
        let cancelled = false
        ;(async () => {
          try {
            const result = await getJson(`${ROUTE}/config`)
            if (cancelled) return
            setConfig(result)
            // Follow mode starts in the agent's workspace; manual mode remembers
            // the folder the user picked.
            const workspace = result.workspace || result.defaultFolder
            const last = followWorkspace ? workspace : store.get(FOLDER_KEY, result.defaultFolder)
            setFolderDraft(last || '')
            if (last) await loadFolder(last)
          } catch (err) {
            if (!cancelled) setConfigError(err instanceof Error ? err.message : String(err))
          }
        })()
        return () => { cancelled = true }

      }, [loadFolder, followWorkspace])

      // The agent can switch workspace mid-session; following it must not need a
      // restart.  Cheap poll, and only while follow mode is on.
      useEffect(() => {
        if (!followWorkspace) return undefined
        const timer = setInterval(async () => {
          try {
            const result = await getJson(`${ROUTE}/config`)
            const workspace = result.workspace || result.defaultFolder
            setConfig(result)
            if (workspace && workspace !== folderRef.current) {
              setFolderDraft(workspace)
              await loadFolder(workspace)
            }
          } catch { /* best effort */ }
        }, 5000)
        return () => clearInterval(timer)
      }, [followWorkspace, loadFolder])

      useEffect(() => {
        let cancelled = false
        ;(async () => {
          try {
            const result = await getJson(`${ROUTE}/agent`)
            if (!cancelled) {
              setAgentOn(result.enabled !== false)
              setAgentLinked(result.linked === true)
            }
          } catch { /* the switch is optional */ }
        })()
        return () => { cancelled = true }
      }, [])

      const toggleAgent = useCallback(async () => {
        const next = !agentOn
        setAgentOn(next)
        try {
          const result = await postJson(`${ROUTE}/agent`, { enabled: next })
          setAgentOn(result.enabled !== false)
          setAgentLinked(result.linked === true)
        } catch {
          setAgentOn(!next)
        }
      }, [agentOn])

      const tabsRef = useRef(tabs)
      useEffect(() => { tabsRef.current = tabs }, [tabs])

      const rememberTabs = useCallback((next, active) => {
        setTabs(next)
        store.set(TABS_KEY, JSON.stringify(next))
        if (active !== undefined) {
          setActivePath(active)
          store.set(TABS_ACTIVE, active)
        }
      }, [])

      /** Add or refresh one tab. Uses the functional form so a close() that just
       *  removed this path cannot be undone by a stale list. */
      const upsertTab = useCallback((entry) => {
        setTabs((list) => {
          const next = list.some((tab) => tab.path === entry.path)
            ? list.map((tab) => (tab.path === entry.path ? entry : tab))
            : list.concat([entry])
          store.set(TABS_KEY, JSON.stringify(next))
          return next
        })
        setActivePath(entry.path)
        store.set(TABS_ACTIVE, entry.path)
      }, [])

      const openFile = useCallback(async (path, page, options = {}) => {
        store.set(LAST_DOC, path)
        setSelected(null)
        const state = await runOp({ action: 'open', path, page: page ?? 1 }, options)
        if (state) {
          setDoc(state)
          setError('')
          store.set(FOLDER_KEY, state.folder)
          if (state.folder !== folder) setFolder(state.folder)
          upsertTab({ path: state.path, name: state.name || state.path })
        }
        return state
      }, [runOp, folder, upsertTab])

      const closeTab = useCallback(async (path) => {
        const list = tabsRef.current.filter((tab) => tab.path !== path)
        if (path !== activePath) {
          rememberTabs(list, activePath)
          return
        }
        const next = list[list.length - 1]
        rememberTabs(list, next ? next.path : '')
        if (next) {
          try {
            await openFile(next.path, 1)
          } catch {
            setDoc(null)
          }
        } else {
          setDoc(null)
          setSelected(null)
          store.drop(LAST_DOC)
        }
      }, [activePath, openFile, rememberTabs])

      const switchTab = useCallback(async (path) => {
        if (!path || path === activePath) return
        try {
          await openFile(path, 1, { rethrow: true })
        } catch (error) {
          const message = error instanceof Error ? error.message : String(error)
          // A tab can outlive its file (deleted, moved, another folder opened):
          // drop it instead of leaving a dead tab that errors on every click.
          if (/file not found/i.test(message)) {
            await closeTab(path)
            setError('')
            return
          }
          setError(message)
        }
      }, [activePath, openFile, closeTab])

      const openSelected = useCallback(async (shapeId, page, options = {}) => {
        const current = docRef.current
        if (!current) return
        setSelected(shapeId)
        if (options.scrollIntoView) {
          const svgEl = pageRef.current && pageRef.current.querySelector ? pageRef.current.querySelector('svg') : null
          const node = svgEl && svgEl.querySelector(`[data-shape-id="${shapeId}"]`)
          if (node && typeof node.scrollIntoView === 'function') {
            node.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'smooth' })
          }
        }
        const state = await runOp({ action: 'render', path: current.path, page: page ?? current.page, selected: shapeId }, { quiet: true })
        if (state) setDoc(state)
      }, [runOp])

      // Another panel instance (the floating window) starts empty: reopen the
      // drawing this profile last had open, so both windows show the same file.
      const restoredRef = useRef(false)
      useEffect(() => {
        if (doc || restoredRef.current) return
        restoredRef.current = true
        let last = ''
        last = store.get(TABS_ACTIVE, '') || store.get(LAST_DOC)
        if (last) {
          Promise.resolve(openFile(last, 1, { rethrow: true })).catch(() => {
            // The remembered file was moved or deleted: forget the tab as well as
            // the path, so the panel does not come back pointing at nothing.
            store.drop(LAST_DOC)
            setError('')
            closeTab(last)
              .catch(() => {})
              .finally(() => setError(''))
          })
        }
      }, [doc, openFile])

      // Keep the preview honest when the file is edited by the agent or another app.
      useEffect(() => {
        if (!doc) return undefined
        const timer = setInterval(async () => {
          if (busy || !docRef.current) return
          const active = typeof document !== 'undefined' ? document.activeElement : null
          if (active && active.closest && active.closest('.dshv-right')) return
          try {
            const stat = await postJson(`${ROUTE}/op`, { action: 'stat', path: docRef.current.path })
            if (stat.mtime && docRef.current && Math.abs(stat.mtime - docRef.current.mtime) > 0.5) {
              const page = docRef.current.page
              const keep = selectedRef.current
              const fresh = await postJson(`${ROUTE}/op`, {
                action: 'render', path: docRef.current.path, page, selected: keep ?? undefined,
              })
              setDoc(fresh)
              setNotice(t('externalChanged'))
            }
          } catch {
            /* polling is best-effort */
          }
        }, POLL_MS)
        return () => clearInterval(timer)
      }, [doc?.path, busy, t])

      const chooseFolder = useCallback(async () => {
        try {
          const picked = await pickFolder()
          if (picked) {
            setFollow(false)
            await loadFolder(picked)
          }
        } catch (err) {
          setFilesError(err instanceof Error ? err.message : String(err))
        }
      }, [pickFolder, loadFolder, setFollow])

      const openFolderManually = useCallback(async (target) => {
        setFollow(false)
        await loadFolder(target)
      }, [loadFolder, setFollow])

      const shape = useMemo(() => {
        if (!doc || !selected) return null
        return (doc.shapes || []).find((s) => s.id === selected) || null
      }, [doc, selected])

      const detail = doc?.detail && doc.detail.id === selected ? doc.detail : null

      const commitText = useCallback((text) => {
        const current = docRef.current
        if (!current || !selectedRef.current) return
        runOp({ action: 'set_text', path: current.path, page: current.page, shape_id: selectedRef.current, text })
      }, [runOp])

      const commitCell = useCallback((cells) => {
        const current = docRef.current
        if (!current || !selectedRef.current) return
        // The user typed the value themselves: replacing a formula is intended.
        runOp({ action: 'set_cells', path: current.path, page: current.page, shape_id: selectedRef.current, cells, force: true })
      }, [runOp])

      const commitMove = useCallback((geometry) => {
        const current = docRef.current
        if (!current || !selectedRef.current) return
        runOp({ action: 'move', path: current.path, page: current.page, shape_id: selectedRef.current, ...geometry })
      }, [runOp])

      const commitAddPort = useCallback(() => {
        const current = docRef.current
        if (!current || !selectedRef.current) return
        runOp({ action: 'add_port', path: current.path, page: current.page, shape_id: selectedRef.current, x: 0.5, y: 0.5 })
      }, [runOp])

      const commitParagraph = useCallback((bullet) => {
        const current = docRef.current
        if (!current || !selectedRef.current) return
        runOp({ action: 'paragraph', path: current.path, page: current.page, shape_id: selectedRef.current, bullet })
      }, [runOp])

      const commitLine = useCallback((start, end) => {
        const current = docRef.current
        if (!current || !selectedRef.current) return
        runOp({ action: 'set_line', path: current.path, page: current.page, shape_id: selectedRef.current, start, end })
      }, [runOp])

      // Drop a new shape where it can actually be seen.  Every insert used to land on
      // the exact centre of the page, so a second rectangle sat perfectly on top of
      // the first: the canvas did not change and the click looked like it had failed.
      const freeSpot = (current, w, h) => {
        const { w: pageW, h: pageH } = current.pageSize
        const boxes = (current.shapes || []).filter((s) => !s.connector && s.bbox).map((s) => s.bbox)
        const hits = (bx) => boxes.some((b) => bx.x < b.x + b.w - 0.02 && bx.x + bx.w > b.x + 0.02
          && bx.y < b.y + b.h - 0.02 && bx.y + bx.h > b.y + 0.02)
        let x = (pageW - w) / 2
        let y = (pageH - h) / 2
        for (let i = 0; i < 40; i += 1) {
          if (!hits({ x, y, w, h })) break
          x += 0.3
          y -= 0.3
          if (x + w > pageW - 0.1) { x = 0.4; y -= 0.3 }
          if (y < 0.1) { y = pageH - h - 0.4; x += 0.3 }
        }
        return {
          x: Math.round(Math.max(0.05, Math.min(x, Math.max(0.05, pageW - w - 0.05))) * 1000) / 1000,
          y: Math.round(Math.max(0.05, Math.min(y, Math.max(0.05, pageH - h - 0.05))) * 1000) / 1000,
        }
      }

      const addShape = useCallback((kind) => {
        const current = docRef.current
        if (!current) return
        const { w: pageW, h: pageH } = current.pageSize
        const base = { action: 'add_shape', path: current.path, page: current.page, kind }
        const land = (state) => {
          // select it straight away: the handles should be there without a second click
          if (state && state.detail) {
            setDoc(state)
            setSelected(state.detail.id)
          }
        }
        if (kind === 'text') {
          const spot = freeSpot(current, Math.max(2, pageW - 1.2), 0.7)
          runOp({ ...base, x: spot.x, y: spot.y, w: Math.max(2, pageW - 1.2), h: 0.7, text: t('textShape') }).then(land)
        } else if (kind === 'line') {
          runOp({ ...base, x: pageW / 2 - 1, y: pageH / 2, w: 2, h: 1.2 }).then(land)
        } else {
          const spot = freeSpot(current, 1.8, 0.9)
          const item = SHAPE_KINDS.find((k) => k.kind === kind)
          const label = item ? (isZh ? item.zh : item.en) : t('addRect')
          runOp({ ...base, x: spot.x, y: spot.y, w: 1.8, h: 0.9, text: label }).then(land)
        }
      }, [runOp, t])

      const audit = useCallback(async () => {
        const current = docRef.current
        if (!current) return
        setError('')
        try {
          const result = await postJson(`${ROUTE}/op`, { action: 'validate', path: current.path, page: current.page })
          if (!result.ok) throw new Error(result.error || 'validate failed')
          const bad = (result.issues || []).filter((item) => item.level !== 'info')
          if (!bad.length) {
            setNotice(t('validateClean'))
          } else {
            const head = bad.slice(0, 3).map((item) => `#${item.shape} ${item.message}`).join('；')
            setError(`${t('validateIssues')}${bad.length} · ${head}`)
          }
        } catch (cause) {
          setError(cause instanceof Error ? cause.message : String(cause))
        }
      }, [t])

      const rasterizeSvgInBrowser = useCallback(async (svgMarkup, fileName) => {
        if (!svgMarkup) throw new Error('No SVG preview available to export.')
        const parsed = new DOMParser().parseFromString(svgMarkup, 'image/svg+xml')
        const svgEl = parsed.documentElement
        const vb = (svgEl.getAttribute('viewBox') || '').trim().split(/[\s,]+/).map(Number)
        const vbW = (vb.length === 4 && vb[2] > 0) ? vb[2] : (parseFloat(svgEl.getAttribute('width')) || 960) / 96
        const vbH = (vb.length === 4 && vb[3] > 0) ? vb[3] : (parseFloat(svgEl.getAttribute('height')) || 720) / 96
        const pxW = Math.max(200, Math.min(4096, Math.round(vbW * 192)))
        const pxH = Math.max(200, Math.min(4096, Math.round(vbH * 192)))
        svgEl.setAttribute('width', String(pxW))
        svgEl.setAttribute('height', String(pxH))
        const xml = new XMLSerializer().serializeToString(svgEl)
        const blob = new Blob([xml], { type: 'image/svg+xml;charset=utf-8' })
        const url = URL.createObjectURL(blob)
        try {
          const img = await new Promise((resolve, reject) => {
            const el = new Image()
            el.onload = () => resolve(el)
            el.onerror = () => reject(new Error('Browser SVG-to-PNG conversion failed.'))
            el.src = url
          })
          const canvas = document.createElement('canvas')
          canvas.width = pxW
          canvas.height = pxH
          const ctx2d = canvas.getContext('2d')
          ctx2d.fillStyle = '#FFFFFF'
          ctx2d.fillRect(0, 0, pxW, pxH)
          ctx2d.drawImage(img, 0, 0, pxW, pxH)
          const pngBlob = await new Promise((resolve, reject) => {
            canvas.toBlob((b) => (b ? resolve(b) : reject(new Error('PNG encode failed.'))), 'image/png')
          })
          const dlUrl = URL.createObjectURL(pngBlob)
          const a = document.createElement('a')
          a.href = dlUrl
          a.download = fileName
          document.body.appendChild(a)
          a.click()
          a.remove()
          setTimeout(() => URL.revokeObjectURL(dlUrl), 1000)
        } finally {
          URL.revokeObjectURL(url)
        }
      }, [])

      const exportSvg = useCallback(async () => {
        const current = docRef.current
        if (!current) return
        try {
          const result = await postJson(`${ROUTE}/op`, {
            action: 'export', path: current.path, page: current.page, format: 'svg',
          })
          setNotice(`${t('exported')}: ${result.out || result.path || ''}`)
          setError('')
        } catch (error) {
          setError(error instanceof Error ? error.message : String(error))
        }
      }, [t])

      const exportPng = useCallback(async () => {
        const current = docRef.current
        if (!current) return
        const pngName = (current.name || 'drawing').replace(/\.(vsdx|vsdm)$/i, '') + '.png'
        if (config && config.pillowOk === false && current.svg) {
          try {
            await rasterizeSvgInBrowser(current.svg, pngName)
            setNotice(t('exportedBrowser'))
            setError('')
            return
          } catch (fallbackErr) {
            setError(fallbackErr instanceof Error ? fallbackErr.message : String(fallbackErr))
            return
          }
        }
        try {
          const result = await postJson(`${ROUTE}/op`, {
            action: 'export', path: current.path, page: current.page, format: 'png', grid: showGrid,
          })
          setNotice(`${t('exported')}: ${result.out || result.path || ''}`)
          setError('')
        } catch (error) {
          const msg = error instanceof Error ? error.message : String(error)
          if (/pillow|pil|no module named/i.test(msg) && current.svg) {
            try {
              await rasterizeSvgInBrowser(current.svg, pngName)
              setNotice(t('exportedBrowser'))
              setError('')
              return
            } catch { /* fall through to original error */ }
          }
          setError(msg)
        }
      }, [config, rasterizeSvgInBrowser, showGrid, t])

      const recheckPython = useCallback(async () => {
        setPythonSetupBusy(true)
        setPythonSetupMsg('')
        try {
          const result = await getJson(`${ROUTE}/config?refresh=1`)
          setConfig(result)
          if (result.pythonOk) {
            setError('')
            const target = followWorkspace ? (result.workspace || result.defaultFolder) : (folderRef.current || result.defaultFolder)
            if (target) {
              setFolderDraft(target)
              await loadFolder(target)
            }
          }
        } catch (err) {
          setPythonSetupMsg(err instanceof Error ? err.message : String(err))
        } finally {
          setPythonSetupBusy(false)
        }
      }, [followWorkspace, loadFolder])

      const installPython = useCallback(async () => {
        setPythonSetupBusy(true)
        setPythonSetupMsg('')
        try {
          await postJson(`${ROUTE}/setup-python`, {})
          const result = await getJson(`${ROUTE}/config?refresh=1`)
          setConfig(result)
          if (result.pythonOk) {
            setNotice(t('pythonInstallDone'))
            setError('')
            const target = followWorkspace ? (result.workspace || result.defaultFolder) : (folderRef.current || result.defaultFolder)
            if (target) {
              setFolderDraft(target)
              await loadFolder(target)
            }
          }
        } catch (err) {
          setPythonSetupMsg(err instanceof Error ? err.message : String(err))
        } finally {
          setPythonSetupBusy(false)
        }
      }, [followWorkspace, loadFolder, t])

      const loadStencil = useCallback(async () => {
        const file = stencilPath.trim()
        if (!file) return
        setStencilError('')
        try {
          const result = await postJson(`${ROUTE}/op`, { action: 'stencils', file })
          setStencilMasters(result.masters || [])
          setStencilFile(result.file || file)
        } catch (error) {
          setStencilMasters([])
          setStencilError(error instanceof Error ? error.message : String(error))
        }
      }, [stencilPath])

      const insertMaster = useCallback((master) => {
        const current = docRef.current
        if (!current || !stencilFile) return
        const { w: pageW, h: pageH } = current.pageSize
        runOp({
          action: 'stencil_add',
          path: current.path,
          page: current.page,
          file: stencilFile,
          master: master.id,
          x: pageW / 2 - 1,
          y: pageH / 2 - 0.6,
        })
      }, [runOp, stencilFile])

      const removeShape = useCallback((options = {}) => {
        const current = docRef.current
        if (!current || !selectedRef.current) return
        if (options.confirm !== false && !window.confirm(t('deleteConfirm', { id: selectedRef.current }))) return
        runOp({ action: 'delete', path: current.path, page: current.page, shape_id: selectedRef.current })
      }, [runOp, t])

      useEffect(() => {
        const onKey = (event) => {
          const root = rootRef.current
          if (!root) return
          const path = typeof event.composedPath === 'function' ? event.composedPath() : []
          const active = document.activeElement
          // The DSH shell keeps focus on its own body, and a panel wrapped in a
          // shadow root retargets event.target to the host: both made the old
          // "is the event inside the panel" test fail, so shortcuts died in the
          // app while still working in the standalone harness.  composedPath()
          // plus the focused-root check covers both cases.
          const inside = path.includes(root) || root.contains(event.target)
            || root === active || (active && root.contains(active))
          if (!inside) return
          const tag = active ? active.tagName : ''
          const typing = tag === 'INPUT' || tag === 'TEXTAREA' || (active && active.isContentEditable)
          if (typing) return
          const key = String(event.key || '').toLowerCase()
          const take = () => { event.preventDefault(); event.stopPropagation() }
          if (createOpen || guideOpen || tourStep >= 0) {
            if (key === 'escape') {
              take()
              if (createOpen) setCreateOpen(false)
              else if (guideOpen) setGuideOpen(false)
              else setTourStep(-1)
            }
            return
          }
          if ((event.ctrlKey || event.metaKey) && (key === 'z' || key === 'y')) {
            take()
            // Ctrl+Z undo, Ctrl+Shift+Z / Ctrl+Y redo (both conventions).
            undoTo(key === 'y' || event.shiftKey ? 'redo' : 'undo')
            return
          }
          if ((event.ctrlKey || event.metaKey) && key === 'd') {
            // duplicate the selection: a common companion to Del.
            // This used to only swallow the shortcut and print a hint.
            take()
            duplicateSelection()
            return
          }
          if (event.ctrlKey || event.metaKey || event.altKey) return
          if (key === 'delete' || key === 'backspace') {
            if (!selectedRef.current) return
            take()
            removeShape({ confirm: false })
            return
          }
          if (key === 'escape') {
            take()
            if (toolRef.current !== 'select') {
              setTool('select')
              setLinkFrom(null)
              return
            }
            setSelected(null)
          }
        }
        // Capture phase: DSH installs its own document-level shortcuts, and a
        // bubbling listener loses Ctrl+Z to them before the panel sees it.
        document.addEventListener('keydown', onKey, true)
        return () => document.removeEventListener('keydown', onKey, true)
      }, [undoTo, removeShape, duplicateSelection, createOpen, guideOpen, tourStep])

      const useGuide = useCallback(async (direction) => {
        const current = docRef.current
        const id = selectedRef.current
        if (!current || !id) return
        setBusy(true)
        try {
          const probe = await postJson(`${ROUTE}/op`, {
            action: 'probe', path: current.path, page: current.page, shape_id: id, direction,
          })
          if (probe && probe.target) {
            await postJson(`${ROUTE}/op`, {
              action: 'connect', path: current.path, page: current.page,
              from: id, to: probe.target,
            })
            setNotice(t('connectedTo', { id: probe.target }))
          } else {
            const made = await postJson(`${ROUTE}/op`, {
              action: 'duplicate', path: current.path, page: current.page,
              shape_id: id, direction, connect: true,
            })
            setNotice(t('duplicatedAs', { id: made && made.shape_id ? made.shape_id : '' }))
          }
          const fresh = await runOp({
            action: 'render', path: current.path, page: current.page, selected: id,
          }, { quiet: true })
          if (fresh) setDoc(fresh)
        } catch (err) {
          setError(String(err && err.message ? err.message : err))
        } finally {
          setBusy(false)
        }
      }, [runOp, t])

      const routeStyle = useCallback((style) => {
        const current = docRef.current
        if (!current || !selectedRef.current) return
        runOp({ action: 'route_style', path: current.path, page: current.page,
          shape_id: selectedRef.current, style })
      }, [runOp])

      const connectTo = useCallback((targetId, label) => {
        const current = docRef.current
        if (!current || !selectedRef.current || !targetId) return
        runOp({ action: 'connect', path: current.path, page: current.page, from: selectedRef.current, to: targetId, label })
      }, [runOp])

      const setProp = useCallback((name, value) => {
        const current = docRef.current
        if (!current || !selectedRef.current) return
        runOp({ action: 'set_prop', path: current.path, page: current.page, shape_id: selectedRef.current, name, value })
      }, [runOp])

      const viewBox = doc ? `0 0 ${doc.pageSize.w} ${doc.pageSize.h}` : '0 0 1 1'

      /* ---- canvas: hit testing, snapping, guides, drag, marquee ---- */

      const onCanvasClick = (event) => {
        const node = event.target instanceof Element ? event.target.closest('[data-shape-id]') : null
        const id = node ? node.getAttribute('data-shape-id') : null
        if (tool === 'link') {
          const current = docRef.current
          const target = current && id ? current.shapes.find((item) => item.id === id) : null
          if (!target || target.connector) return
          if (!linkFrom) {
            setLinkFrom(id)
            setNotice(t('linkPickTarget', { id }))
            return
          }
          if (linkFrom === id) return
          runOp({ action: 'connect', path: current.path, page: current.page, from: linkFrom, to: id })
            .then((state) => { if (state) setDoc(state) })
          setLinkFrom(null)
          setNotice(t('connectedTo', { id }))
          return
        }
        if (node) {
          if (id) openSelected(id)
          return
        }
        setSelected(null)
      }

      const dragRef = useRef(null)

      const SNAP = 0.35           // inches; about one grid cell at 100% zoom
      // A connector run needs a much finer magnet than a whole shape: 0.35in
      // covered a whole grid cell, so a small drag jumped between two nearby
      // alignment lines instead of following the pointer.
      const SNAP_FINE = 0.05

      // Four connection points of a box, in sheet coordinates.  The engine ships the
      // real Connection rows when a shape has them; the side midpoints are the
      // fallback Visio itself uses.
      const portsOf = (item) => {
        if (!item) return []
        if (item.ports && item.ports.length) return item.ports
        const b = item.bbox
        if (!b) return []
        const cx = b.x + b.w / 2
        const cy = b.y + b.h / 2
        const pts = [
          [b.x, cy],
          [b.x + b.w, cy],
          [cx, b.y],
          [cx, b.y + b.h],
        ]
        const ang = Number(item.angle) || 0
        if (!ang) return pts
        const rad = ang * Math.PI / 180
        const ca = Math.cos(rad)
        const sa = Math.sin(rad)
        return pts.map(([px, py]) => [
          cx + (px - cx) * ca - (py - cy) * sa,
          cy + (px - cx) * sa + (py - cy) * ca,
        ])
      }

      const snapEdges = (bbox, shapes, id) => {
        const xs = []
        const ys = []
        const ports = []
        for (const other of (shapes || [])) {
          if (other.id === id || other.connector || other.line || !other.bbox) continue
          const o = other.bbox
          xs.push(o.x, o.x + o.w, o.x + o.w / 2)
          ys.push(o.y, o.y + o.h, o.y + o.h / 2)
          // Connection points are a second pair of alignment dimensions on top of
          // the box edges: their x lines up vertically, their y horizontally.
          for (const p of portsOf(other)) ports.push({ x: p[0], y: p[1], id: other.id })
        }
        return { xs, ys, ports }
      }

      const nearest = (value, list) => {
        let best = null
        let dist = SNAP
        for (const v of list) {
          const d = Math.abs(v - value)
          if (d <= dist) { best = v; dist = d }
        }
        return best
      }

      /** Dashed guide line inside the page svg: the visible half of snapping. */
      const guideLine = (svgEl, id, x1, y1, x2, y2, color) => {
        if (!svgEl) return
        let el = svgEl.querySelector('#' + id)
        if (!el) {
          el = document.createElementNS('http://www.w3.org/2000/svg', 'line')
          el.setAttribute('id', id)
          el.setAttribute('stroke-width', '1')
          el.setAttribute('vector-effect', 'non-scaling-stroke')
          el.setAttribute('stroke-dasharray', '4 3')
          el.setAttribute('pointer-events', 'none')
          svgEl.appendChild(el)
        }
        el.setAttribute('stroke', color || '#E5484D')
        el.setAttribute('x1', Number(x1).toFixed(4)); el.setAttribute('y1', Number(y1).toFixed(4))
        el.setAttribute('x2', Number(x2).toFixed(4)); el.setAttribute('y2', Number(y2).toFixed(4))
        el.style.display = ''
      }

      const hideGuide = (svgEl, id) => {
        const el = svgEl && svgEl.querySelector('#' + id)
        if (el) el.style.display = 'none'
      }

      const moveDrag = (event) => {
        const drag = dragRef.current
        if (!drag) return
        const dxPx = event.clientX - drag.startX
        const dyPx = event.clientY - drag.startY
        if (!drag.moved && Math.abs(dxPx) + Math.abs(dyPx) < 3) return
        drag.moved = true
        drag.dx = dxPx / drag.scale
        drag.dy = dyPx / drag.scale
        // Alignment snapping, in two tiers.
        //
        // Tier 1 (new) is connection points: when one of this box's ports lands on
        // the same x or the same y as a port of another shape, the box sticks there
        // and a blue guide joins the two ports.  That is what makes a pair of boxes
        // line up so the connector between them comes out perfectly straight.
        // Tier 2 (unchanged) is the box edges and centre lines, drawn in red.
        if (!drag.isConn && drag.cands) {
          const b = drag.bbox
          drag.portX = null
          drag.portY = null
          if (!event.altKey && drag.cands.ports && drag.cands.ports.length) {
            const ownPorts = (tx, ty) => ([
              [tx, ty + b.h / 2], [tx + b.w, ty + b.h / 2],
              [tx + b.w / 2, ty], [tx + b.w / 2, ty + b.h],
            ])
            let bestX = null
            let bestY = null
            for (const own of ownPorts(b.x + drag.dx, b.y - drag.dy)) {
              for (const p of drag.cands.ports) {
                const dX = Math.abs(p.x - own[0])
                if (dX <= SNAP && (!bestX || dX < bestX.d)) {
                  bestX = { d: dX, shift: p.x - own[0], from: own[1], to: p.y, at: p.x }
                }
                const dY = Math.abs(p.y - own[1])
                if (dY <= SNAP && (!bestY || dY < bestY.d)) {
                  bestY = { d: dY, shift: p.y - own[1], from: own[0], to: p.x, at: p.y }
                }
              }
            }
            if (bestX) {
              drag.dx += bestX.shift
              drag.portX = { at: bestX.at, from: bestX.from, to: bestX.to }
            }
            if (bestY) {
              drag.dy -= bestY.shift
              drag.portY = { at: bestY.at, from: bestY.from, to: bestY.to }
            }
          }
          const nx = b.x + drag.dx
          const ny = b.y - drag.dy
          // tier 2 only fills the axis tier 1 left free, so the two never fight
          const leftHit = drag.portX ? null : nearest(nx, drag.cands.xs)
          const rightHit = drag.portX ? null : nearest(nx + b.w, drag.cands.xs)
          const centreXHit = drag.portX ? null : nearest(nx + b.w / 2, drag.cands.xs)
          if (!drag.portX) {
            if (leftHit !== null) drag.dx = leftHit - b.x
            else if (rightHit !== null) drag.dx = rightHit - b.w - b.x
            else if (centreXHit !== null) drag.dx = centreXHit - b.w / 2 - b.x
          }
          const topHit = drag.portY ? null : nearest(ny + b.h, drag.cands.ys)
          const bottomHit = drag.portY ? null : nearest(ny, drag.cands.ys)
          const centreYHit = drag.portY ? null : nearest(ny + b.h / 2, drag.cands.ys)
          if (!drag.portY) {
            if (topHit !== null) drag.dy = b.y + b.h - topHit
            else if (bottomHit !== null) drag.dy = b.y - bottomHit
            else if (centreYHit !== null) drag.dy = b.y + b.h / 2 - centreYHit
          }
          drag.snapped = (leftHit !== null || rightHit !== null || centreXHit !== null
            || topHit !== null || bottomHit !== null || centreYHit !== null
            || drag.portX !== null || drag.portY !== null)
          drag.snapX = drag.portX ? drag.portX.at
            : ((leftHit !== null) ? leftHit : ((rightHit !== null) ? rightHit
              : ((centreXHit !== null) ? centreXHit : null)))
          drag.snapY = drag.portY ? drag.portY.at
            : ((topHit !== null) ? topHit : ((bottomHit !== null) ? bottomHit
              : ((centreYHit !== null) ? centreYHit : null)))
          // nothing aligned: fall back to the 0.25in grid, unless Alt is held
          if (!event.altKey) {
            if (drag.snapX === null) {
              const gx = Math.round((b.x + drag.dx) * 4) / 4
              if (Math.abs(gx - (b.x + drag.dx)) < 0.13) {
                drag.dx = gx - b.x
                drag.snapX = gx
              }
            }
            if (drag.snapY === null) {
              const gy = Math.round((b.y - drag.dy) * 4) / 4
              if (Math.abs(gy - (b.y - drag.dy)) < 0.13) {
                drag.dy = b.y - gy
                drag.snapY = gy
              }
            }
          }
          const svgEl = drag.svg
          if (svgEl) {
            const H = drag.pageH || 0
            // A connection-point guide only spans the two ports it joins, which is
            // what makes it read as "these two points line up" rather than as a
            // page-wide ruler.
            if (drag.portX) {
              guideLine(svgEl, 'dshv-portguide-x', drag.portX.at, H - Math.max(drag.portX.from, drag.portX.to),
                drag.portX.at, H - Math.min(drag.portX.from, drag.portX.to), '#2F6FBF')
            } else hideGuide(svgEl, 'dshv-portguide-x')
            if (drag.portY) {
              guideLine(svgEl, 'dshv-portguide-y', Math.min(drag.portY.from, drag.portY.to), H - drag.portY.at,
                Math.max(drag.portY.from, drag.portY.to), H - drag.portY.at, '#2F6FBF')
            } else hideGuide(svgEl, 'dshv-portguide-y')
            // A connection-point match already draws its own short blue guide, so the
            // page-wide red ruler would only clutter it.
            if (drag.snapX !== null && !drag.portX) guideLine(svgEl, 'dshv-snap-x', drag.snapX, 0, drag.snapX, H)
            else hideGuide(svgEl, 'dshv-snap-x')
            if (drag.snapY !== null && !drag.portY) guideLine(svgEl, 'dshv-snap-y', 0, H - drag.snapY, drag.pageW, H - drag.snapY)
            else hideGuide(svgEl, 'dshv-snap-y')
          }
        }
        const label = drag.isConn && drag.textNode
        if (label) {
          // drag.dx/dy are already in SVG inches (divided by drag.scale above).
          drag.textNode.setAttribute('transform',
            `translate(${drag.dx.toFixed(4)} ${drag.dy.toFixed(4)})`)
        } else {
          drag.node.setAttribute('transform',
            `translate(${(drag.base.x + drag.dx).toFixed(4)} ${(drag.base.y + drag.dy).toFixed(4)})`)
          drag.node.style.opacity = '0.85'
        }
        const tip = tipRef.current
        if (tip && tip.parentElement) {
          const box = tip.parentElement.getBoundingClientRect()
          tip.style.display = 'block'
          tip.style.left = `${event.clientX - box.left + 14}px`
          tip.style.top = `${event.clientY - box.top - 30}px`
          const tipX = (drag.bbox.x + drag.dx).toFixed(3)
          const tipY = (drag.bbox.y - drag.dy).toFixed(3)
          tip.textContent = `X ${tipX}   Y ${tipY}${drag.snapped ? '   [snap]' : ''}`
        }
      }

      const upDrag = () => {
        const drag = dragRef.current
        dragRef.current = null
        window.removeEventListener('pointermove', moveDrag)
        window.removeEventListener('pointerup', upDrag)
        window.removeEventListener('pointercancel', upDrag)
        window.removeEventListener('blur', upDrag)
        if (tipRef.current) tipRef.current.style.display = 'none'
        const svgEl = drag && drag.svg
        if (svgEl) {
          for (const gid of ['dshv-snap-x', 'dshv-snap-y', 'dshv-portguide-x', 'dshv-portguide-y']) {
            const el = svgEl.querySelector('#' + gid)
            if (el) el.remove()
          }
        }
        if (!drag) return
        drag.node.style.opacity = ''
        if (!drag.moved) {
          drag.node.removeAttribute('transform')
          if (drag.textNode) drag.textNode.removeAttribute('transform')
          return
        }
        const current = docRef.current
        if (!current) return
        if (drag.isConn && drag.textNode) {
          runOp({
            action: 'move_label', path: current.path, page: current.page, shape_id: drag.id,
            // drag.dx/dy are already in drawing inches; flip y for Visio upward coords.
            dx: Math.round(drag.dx * 1000) / 1000, dy: Math.round(-drag.dy * 1000) / 1000,
          }).then((saved) => {
            if (drag.textNode) drag.textNode.removeAttribute('transform')
            return saved
          })
          return
        }
        const pageSize = current.pageSize || { w: 11, h: 8.5 }
        const x = Math.round(Math.min(Math.max(0, drag.bbox.x + drag.dx), Math.max(0, pageSize.w - drag.bbox.w)) * 1000) / 1000
        const y = Math.round(Math.min(Math.max(0, drag.bbox.y - drag.dy), Math.max(0, pageSize.h - drag.bbox.h)) * 1000) / 1000
        // Commit through the normal path so the response carries BOTH the new
        // geometry and the matching svg.  A previous "light" commit updated only
        // the shape list and reconciled the picture in a second request: between
        // the two, handles were placed from the new coordinates into the old
        // picture, so a handle could sit inches away from the line it belonged to.
        runOp({ action: 'move', path: current.path, page: current.page,
          shape_id: drag.id, x, y }).catch(() => {})
      }

      const hoverRef = useRef(null)
      // Any in-progress gesture.  The hover handler rebuilds the four connection
      // dots on every shape change; during a drag those dots both cost a DOM rebuild
      // per frame and sit under elementFromPoint, which made connector drags judder
      // and mis-pick their drop target.
      const draggingRef = useRef(false)

      // Hovering a shape reveals its connection points.  Dragging from one of those
      // dots to another shape draws a connector between them: one gesture instead of
      // arming a tool and clicking two shapes.
      const onCanvasPointerMove = (event) => {
        if (draggingRef.current) return
        const current = docRef.current
        const svgEl = event.currentTarget.querySelector('svg')
        if (!current || !svgEl) return
        if (tool !== 'select') {
          const stale = svgEl.querySelector('#dshv-ports')
          if (stale) stale.remove()
          hoverRef.current = null
          return
        }
        const node = event.target instanceof Element ? event.target.closest('[data-shape-id]') : null
        const id = node ? node.getAttribute('data-shape-id') : null
        if (id === hoverRef.current) return
        hoverRef.current = id
        setHoveredId(id)
        const old = svgEl.querySelector('#dshv-ports')
        if (old) old.remove()
        const item = id ? (current.shapes || []).find((s) => s.id === id) : null
        if (!item || item.connector || item.line || !item.bbox) return
        const pts = portsOf(item)
        if (!pts.length) return
        const H = current.pageSize.h
        const ns = 'http://www.w3.org/2000/svg'
        const g = document.createElementNS(ns, 'g')
        g.setAttribute('id', 'dshv-ports')
        pts.forEach((p, i) => {
          const c = document.createElementNS(ns, 'circle')
          c.setAttribute('cx', p[0])
          c.setAttribute('cy', H - p[1])
          c.setAttribute('r', '0.075')
          c.setAttribute('fill', '#2FBF71')
          c.setAttribute('data-port-role', 'start')
          c.setAttribute('title', t('portStartTip'))
          c.setAttribute('fill-opacity', '0.95')
          c.setAttribute('stroke', '#FFFFFF')
          c.setAttribute('stroke-width', '2')
          c.setAttribute('vector-effect', 'non-scaling-stroke')
          c.setAttribute('data-port', item.id + ':' + i)
          c.setAttribute('class', 'dshv-portDot')
          g.appendChild(c)
        })
        svgEl.appendChild(g)
      }

      const onCanvasPointerLeave = (event) => {
        const svgEl = event.currentTarget.querySelector('svg')
        hoverRef.current = null
        setHoveredId(null)
        const g = svgEl && svgEl.querySelector('#dshv-ports')
        if (g) g.remove()
      }

      const onCanvasPointerDown = (event) => {
        // A gesture is starting: stop the hover handler from rebuilding dots and
        // stealing hit-tests until the pointer is released anywhere.
        draggingRef.current = true
        const endDragFlag = () => { draggingRef.current = false }
        window.addEventListener('pointerup', endDragFlag, { once: true, capture: true })
        window.addEventListener('pointercancel', endDragFlag, { once: true, capture: true })
        window.addEventListener('contextmenu', endDragFlag, { once: true, capture: true })
        // Right button always pans the canvas, whatever tool is active.  This is
        // the one gesture that must not be swallowed by a shape under the cursor.
        if (event.button === 2) {
          const wrap0 = canvasBox.current
          if (!wrap0) return
          event.preventDefault()
          const p0 = { x: event.clientX, y: event.clientY, left: wrap0.scrollLeft, top: wrap0.scrollTop }
          const move0 = (e) => {
            wrap0.scrollLeft = p0.left - (e.clientX - p0.x)
            wrap0.scrollTop = p0.top - (e.clientY - p0.y)
          }
          const up0 = () => {
            window.removeEventListener('pointermove', move0)
            window.removeEventListener('pointerup', up0)
            window.removeEventListener('pointercancel', up0)
          }
          window.addEventListener('pointermove', move0)
          window.addEventListener('pointerup', up0)
          window.addEventListener('pointercancel', up0)
          return
        }
        if (event.button !== 0) return
        const listenDrag = (move, cleanup, commit) => {
          const stop = (e) => {
            window.removeEventListener('pointermove', move)
            window.removeEventListener('pointerup', stop)
            window.removeEventListener('pointercancel', stop)
            window.removeEventListener('blur', stop)
            if (cleanup) cleanup()
            if (commit && e && e.type === 'pointerup') commit(e)
          }
          window.addEventListener('pointermove', move)
          window.addEventListener('pointerup', stop)
          window.addEventListener('pointercancel', stop)
          window.addEventListener('blur', stop)
        }
        if (tool === 'hand') {
          const wrap = canvasBox.current
          if (!wrap) return
          event.preventDefault()
          panRef.current = { x: event.clientX, y: event.clientY, left: wrap.scrollLeft, top: wrap.scrollTop }
          const move = (e) => {
            const pan = panRef.current
            if (!pan) return
            wrap.scrollLeft = pan.left - (e.clientX - pan.x)
            wrap.scrollTop = pan.top - (e.clientY - pan.y)
          }
          listenDrag(move, () => { panRef.current = null })
          return
        }
        const sheetOf = (current, svgEl, cx, cy) => {
          const box = svgEl.getBoundingClientRect()
          const vb = svgEl.viewBox && svgEl.viewBox.baseVal ? svgEl.viewBox.baseVal : null
          if (!vb || !box.width) return null
          const scale = box.width / vb.width
          const pageH = (current.pageSize && current.pageSize.h) || vb.height
          return {
            pt: { x: vb.x + (cx - box.left) / scale, y: pageH - vb.y - (cy - box.top) / scale },
            scale, pageH, vb,
          }
        }
        /** Dashed rectangle that follows a resize drag (the svg is server-rendered). */
        const previewBox = (svgEl, box, pageH) => {
          const nsx = 'http://www.w3.org/2000/svg'
          let el = svgEl.querySelector('#dshv-box-preview')
          if (!el) {
            el = document.createElementNS(nsx, 'rect')
            el.setAttribute('id', 'dshv-box-preview')
            el.setAttribute('fill', 'none')
            el.setAttribute('stroke', '#2F6FBF')
            el.setAttribute('stroke-dasharray', '4 3')
            el.setAttribute('vector-effect', 'non-scaling-stroke')
            el.setAttribute('pointer-events', 'none')
            svgEl.appendChild(el)
          }
          el.setAttribute('x', Number(box.x).toFixed(4))
          el.setAttribute('y', Number(pageH - box.y - box.h).toFixed(4))
          el.setAttribute('width', Number(box.w).toFixed(4))
          el.setAttribute('height', Number(box.h).toFixed(4))
          el.style.display = ''
        }
        /** Dashed preview with an arrow head and a distinct start/end marker.
         *  The engine's own marker defs are keyed by colour; we draw the head as a
         *  small filled triangle so the preview works for any colour and always
         *  shows which end is the target. */
        const previewLine = (svgEl, id, a, b, pageH, color) => {
          const stroke = color || '#2F6FBF'
          let g = svgEl.querySelector('#' + id)
          if (!g) {
            g = document.createElementNS('http://www.w3.org/2000/svg', 'g')
            g.setAttribute('id', id)
            g.setAttribute('pointer-events', 'none')
            g.innerHTML = '<line stroke-width="1.5" stroke-dasharray="5 3" vector-effect="non-scaling-stroke"/>'
              + '<circle class="pv-start" r="0.085" fill="#FFFFFF" stroke-width="2" vector-effect="non-scaling-stroke"/>'
              + '<path class="pv-head" stroke-linejoin="round"/>'
              + '<circle class="pv-end" r="0.055" fill="#FFFFFF" stroke-width="2" vector-effect="non-scaling-stroke"/>'
            svgEl.appendChild(g)
          }
          const x1 = a.x, y1 = pageH - a.y, x2 = b.x, y2 = pageH - b.y
          const ln = g.querySelector('line')
          ln.setAttribute('stroke', stroke)
          ln.setAttribute('x1', x1.toFixed(4)); ln.setAttribute('y1', y1.toFixed(4))
          ln.setAttribute('x2', x2.toFixed(4)); ln.setAttribute('y2', y2.toFixed(4))
          // start = hollow blue dot, end = arrow head + small green dot
          const st = g.querySelector('.pv-start')
          st.setAttribute('cx', x1.toFixed(4)); st.setAttribute('cy', y1.toFixed(4))
          st.setAttribute('stroke', stroke)
          const en = g.querySelector('.pv-end')
          en.setAttribute('cx', x2.toFixed(4)); en.setAttribute('cy', y2.toFixed(4))
          en.setAttribute('stroke', stroke)
          const dx = x2 - x1, dy = y2 - y1
          const len = Math.hypot(dx, dy) || 1
          const ux = dx / len, uy = dy / len
          const size = 0.16
          const bx = x2 - ux * size, by = y2 - uy * size
          const px = -uy, py = ux
          const head = g.querySelector('.pv-head')
          head.setAttribute('d', `M ${x2.toFixed(4)} ${y2.toFixed(4)} L ${(bx + px * size * 0.5).toFixed(4)} ${(by + py * size * 0.5).toFixed(4)} L ${(bx - px * size * 0.5).toFixed(4)} ${(by - py * size * 0.5).toFixed(4)} Z`)
          head.setAttribute('fill', stroke)
          g.style.display = ''
        }
        // ---- resize a shape from one of its eight handles ----------------------
        const resizeHandle = event.target instanceof Element ? event.target.closest('[data-resize]') : null
        if (resizeHandle) {
          event.preventDefault()
          event.stopPropagation()
          const current = docRef.current
          const svgEl = event.currentTarget.querySelector('svg')
          const [id, dir] = String(resizeHandle.getAttribute('data-resize')).split(':')
          const item = current && (current.shapes || []).find((s) => s.id === id)
          const hit = current && svgEl ? sheetOf(current, svgEl, event.clientX, event.clientY) : null
          if (!item || !hit || !svgEl) return
          const b0 = { ...item.bbox }
          const start = { x: event.clientX, y: event.clientY }
          let box = { ...b0 }
          const move = (e) => {
            const dx = (e.clientX - start.x) / hit.scale
            const dy = -(e.clientY - start.y) / hit.scale
            let x = b0.x; let y = b0.y; let w = b0.w; let h = b0.h
            if (dir.includes('e')) w = b0.w + dx
            if (dir.includes('w')) { x = b0.x + dx; w = b0.w - dx }
            if (dir.includes('n')) h = b0.h + dy
            if (dir.includes('s')) { y = b0.y + dy; h = b0.h - dy }
            w = Math.max(0.12, w)
            h = Math.max(0.12, h)
            if (e.shiftKey && dir.length === 2) {
              // Shift keeps the aspect ratio on a corner handle
              const k = Math.max(w / b0.w, h / b0.h)
              w = b0.w * k
              h = b0.h * k
              if (dir.includes('w')) x = b0.x + b0.w - w
              if (dir.includes('s')) y = b0.y + b0.h - h
            }
            box = { x, y, w, h }
            previewBox(svgEl, box, hit.pageH)
            const tip = tipRef.current
            if (tip && tip.parentElement) {
              const host = tip.parentElement.getBoundingClientRect()
              tip.style.display = 'block'
              tip.style.left = `${e.clientX - host.left + 14}px`
              tip.style.top = `${e.clientY - host.top - 30}px`
              tip.textContent = `${box.w.toFixed(2)} × ${box.h.toFixed(2)} in`
            }
          }
          listenDrag(move, () => {
            const el = svgEl.querySelector('#dshv-box-preview')
            if (el) el.remove()
            if (tipRef.current) tipRef.current.style.display = 'none'
          }, () => {
            if (Math.abs(box.w - b0.w) < 0.005 && Math.abs(box.h - b0.h) < 0.005) return
            runOp({ action: 'move', path: current.path, page: current.page, shape_id: id,
              x: box.x, y: box.y, w: box.w, h: box.h })
              .then((state) => { if (state) setDoc(state) })
          })
          return
        }
        // ---- rotate a shape ---------------------------------------------------
        const rotateHandle = event.target instanceof Element ? event.target.closest('[data-rotate]') : null
        if (rotateHandle) {
          event.preventDefault()
          event.stopPropagation()
          const current = docRef.current
          const svgEl = event.currentTarget.querySelector('svg')
          const id = rotateHandle.getAttribute('data-rotate')
          const item = current && (current.shapes || []).find((s) => s.id === id)
          const hit = current && svgEl ? sheetOf(current, svgEl, event.clientX, event.clientY) : null
          if (!item || !hit || !svgEl) return
          const cx = item.bbox.x + item.bbox.w / 2
          const cy = item.bbox.y + item.bbox.h / 2
          const cxSvg = cx
          const cySvg = hit.pageH - cy
          const a0 = Math.atan2(hit.pt.y - cy, hit.pt.x - cx) * 180 / Math.PI
          const base0 = item.angle || 0
          const node = svgEl.querySelector('[data-shape-id="' + id + '"]')
          let deg = base0
          const move = (e) => {
            const p = sheetOf(current, svgEl, e.clientX, e.clientY)
            if (!p) return
            const a1 = Math.atan2(p.pt.y - cy, p.pt.x - cx) * 180 / Math.PI
            deg = base0 + (a1 - a0)
            if (e.shiftKey) deg = Math.round(deg / 15) * 15
            deg = ((deg % 360) + 360) % 360
            if (node) node.setAttribute('transform', `rotate(${(-deg).toFixed(4)} ${cxSvg} ${cySvg})`)
            const tip = tipRef.current
            if (tip && tip.parentElement) {
              const host = tip.parentElement.getBoundingClientRect()
              tip.style.display = 'block'
              tip.style.left = `${e.clientX - host.left + 14}px`
              tip.style.top = `${e.clientY - host.top - 30}px`
              tip.textContent = `${deg.toFixed(1)}°`
            }
          }
          listenDrag(move, () => {
            if (tipRef.current) tipRef.current.style.display = 'none'
          }, () => {
            if (Math.abs(deg - base0) < 0.2) return
            runOp({ action: 'move', path: current.path, page: current.page, shape_id: id, angle: deg })
              .then((state) => { if (state) setDoc(state) })
          })
          return
        }
        if (tool === 'line') {
          event.preventDefault()
          const current = docRef.current
          const svgEl = event.currentTarget.querySelector('svg')
          if (!current || !svgEl) return
          const hit = sheetOf(current, svgEl, event.clientX, event.clientY)
          if (!hit) return
          const from = hit.pt
          let to = from
          const move = (e) => {
            const p = sheetOf(current, svgEl, e.clientX, e.clientY)
            if (!p) return
            to = p.pt
            if (e.shiftKey) {
              // hold Shift for a perfectly horizontal or vertical line
              if (Math.abs(to.x - from.x) >= Math.abs(to.y - from.y)) to = { x: to.x, y: from.y }
              else to = { x: from.x, y: to.y }
            }
            previewLine(svgEl, 'dshv-line-preview', from, to, hit.pageH)
            const tip = tipRef.current
            if (tip && tip.parentElement) {
              const host = tip.parentElement.getBoundingClientRect()
              tip.style.display = 'block'
              tip.style.left = `${e.clientX - host.left + 14}px`
              tip.style.top = `${e.clientY - host.top - 30}px`
              const len = Math.hypot(to.x - from.x, to.y - from.y).toFixed(2)
              tip.textContent = `${to.x.toFixed(2)}, ${to.y.toFixed(2)}  ${t('tipLength', { len })}`
            }
          }
          listenDrag(move, () => {
            const el = svgEl.querySelector('#dshv-line-preview')
            if (el) el.remove()
            if (tipRef.current) tipRef.current.style.display = 'none'
          }, () => {
            if (Math.hypot(to.x - from.x, to.y - from.y) < 0.1) { setTool('select'); return }
            runOp({ action: 'add_line', path: current.path, page: current.page,
              start: [from.x, from.y], end: [to.x, to.y] })
              .then((state) => { if (state) setDoc(state) })
            setTool('select')
            setNotice(t('lineDrawn'))
          })
          return
        }
        // ---- drag from a connection dot to another shape ----------------------
        const portDot = event.target instanceof Element ? event.target.closest('[data-port]') : null
        if (portDot) {
          event.preventDefault()
          event.stopPropagation()
          const current = docRef.current
          const svgEl = event.currentTarget.querySelector('svg')
          const [fromId, idx] = String(portDot.getAttribute('data-port')).split(':')
          const src = current && (current.shapes || []).find((s) => s.id === fromId)
          const hit0 = current && svgEl ? sheetOf(current, svgEl, event.clientX, event.clientY) : null
          if (!src || !hit0) return
          const fromPt = portsOf(src)[Number(idx)] || [hit0.pt.x, hit0.pt.y]
          const from = { x: fromPt[0], y: fromPt[1] }
          let to = from
          // Cache the shape groups once.  Walking every group on each pointermove
          // (and toggling a class on all of them) was the main source of lag.
          const groups = Array.from(svgEl.querySelectorAll('[data-shape-id]'))
          let lastTarget = null
          const move = (e) => {
            const p = sheetOf(current, svgEl, e.clientX, e.clientY)
            if (!p) return
            to = p.pt
            // highlight the shape under the cursor so the drop target is obvious
            const under = document.elementFromPoint(e.clientX, e.clientY)
            const node = under && under.closest ? under.closest('[data-shape-id]') : null
            const targetId = node && node.getAttribute('data-shape-id') !== fromId
              ? node.getAttribute('data-shape-id') : null
            if (targetId !== lastTarget) {
              if (lastTarget) {
                const prev = groups.find((g) => g.getAttribute('data-shape-id') === lastTarget)
                if (prev) prev.classList.remove('dshv-dropTarget')
              }
              if (targetId) {
                const next = groups.find((g) => g.getAttribute('data-shape-id') === targetId)
                if (next) next.classList.add('dshv-dropTarget')
              }
              lastTarget = targetId
            }
            previewLine(svgEl, 'dshv-line-preview', from, to, hit0.pageH)
            const tip = tipRef.current
            if (tip && tip.parentElement) {
              const host = tip.parentElement.getBoundingClientRect()
              const id2 = node && node.getAttribute('data-shape-id')
              tip.style.display = 'block'
              tip.style.left = `${e.clientX - host.left + 14}px`
              tip.style.top = `${e.clientY - host.top - 30}px`
              tip.textContent = id2 && id2 !== fromId
                ? t('tipFromTo', { from: '#' + fromId, to: '#' + id2 })
                : t('connectHint')
            }
          }
          listenDrag(move, () => {
            const el = svgEl.querySelector('#dshv-line-preview')
            if (el) el.remove()
            svgEl.querySelectorAll('[data-shape-id]').forEach((n) => n.classList.remove('dshv-dropTarget'))
            if (tipRef.current) tipRef.current.style.display = 'none'
          }, (e) => {
            const under = document.elementFromPoint(e.clientX, e.clientY)
            const node = under && under.closest ? under.closest('[data-shape-id]') : null
            const toId = node && node.getAttribute('data-shape-id')
            if (!toId || toId === fromId) return
            const dst = (current.shapes || []).find((s) => s.id === toId)
            if (!dst || dst.connector || dst.line) return
            // glue to the port nearest the release point, not to a random edge
            const drop = sheetOf(current, svgEl, e.clientX, e.clientY)
            const dports = portsOf(dst)
            let bestPort = null
            for (const p of dports) {
              const d = (p[0] - drop.pt.x) ** 2 + (p[1] - drop.pt.y) ** 2
              if (!bestPort || d < bestPort.d) bestPort = { d, p }
            }
            runOp({ action: 'connect', path: current.path, page: current.page,
              from: fromId, to: toId,
              from_port: [from.x, from.y],
              to_port: bestPort ? [bestPort.p[0], bestPort.p[1]] : undefined })
              .then((state) => { if (state) setDoc(state) })
            setNotice(t('connectedTo', { id: toId }))
          })
          return
        }
        // ---- drag one end of a line -------------------------------------------
        const lineEnd = event.target instanceof Element ? event.target.closest('[data-line-end]') : null
        if (lineEnd) {
          event.preventDefault()
          event.stopPropagation()
          const current = docRef.current
          const svgEl = event.currentTarget.querySelector('svg')
          const id = lineEnd.getAttribute('data-line-end')
          const which = lineEnd.getAttribute('data-end')
          const item = current && (current.shapes || []).find((s) => s.id === id)
          const hit = current && svgEl ? sheetOf(current, svgEl, event.clientX, event.clientY) : null
          if (!item || !hit || !item.points || item.points.length < 2) return
          const fixed = which === 'start' ? item.points[item.points.length - 1] : item.points[0]
          const startPt = { x: fixed[0], y: fixed[1] }
          let moving = which === 'start' ? item.points[0] : item.points[item.points.length - 1]
          const move = (e) => {
            const p = sheetOf(current, svgEl, e.clientX, e.clientY)
            if (!p) return
            moving = p.pt
            if (e.shiftKey) {
              if (Math.abs(moving.x - startPt.x) >= Math.abs(moving.y - startPt.y)) moving = { x: moving.x, y: startPt.y }
              else moving = { x: startPt.x, y: moving.y }
            }
            previewLine(svgEl, 'dshv-line-preview', startPt, moving, hit.pageH)
            const tip = tipRef.current
            if (tip && tip.parentElement) {
              const host = tip.parentElement.getBoundingClientRect()
              tip.style.display = 'block'
              tip.style.left = `${e.clientX - host.left + 14}px`
              tip.style.top = `${e.clientY - host.top - 30}px`
              tip.textContent = `${moving.x.toFixed(2)}, ${moving.y.toFixed(2)}`
            }
          }
          listenDrag(move, () => {
            const el = svgEl.querySelector('#dshv-line-preview')
            if (el) el.remove()
            if (tipRef.current) tipRef.current.style.display = 'none'
          }, () => {
            const a = which === 'start' ? moving : startPt
            const b = which === 'start' ? startPt : moving
            if (Math.hypot(a.x - b.x, a.y - b.y) < 0.05) return
            runOp({ action: 'set_line', path: current.path, page: current.page, shape_id: id,
              start: [a.x, a.y], end: [b.x, b.y] })
              .then((state) => { if (state) setDoc(state) })
          })
          return
        }
        const endHandle = event.target instanceof Element ? event.target.closest('[data-route-end]') : null
        if (endHandle) {
          event.preventDefault()
          event.stopPropagation()
          const current = docRef.current
          const svgEl = event.currentTarget.querySelector('svg')
          if (!current || !svgEl) return
          const box = svgEl.getBoundingClientRect()
          const vb = svgEl.viewBox && svgEl.viewBox.baseVal ? svgEl.viewBox.baseVal : null
          if (!vb || !box.width) return
          const scale = box.width / vb.width
          const start = { x: event.clientX, y: event.clientY }
          const shapeId = endHandle.getAttribute('data-route-end')
          const which = endHandle.getAttribute('data-end')

          const nearestPort = (wx, wy) => {
            let best = null
            for (const item of current.shapes) {
              if (item.connector || !item.bbox) continue
              for (const port of portsOf(item)) {
                const d = (port[0] - wx) ** 2 + (port[1] - wy) ** 2
                if (!best || d < best.d) best = { id: item.id, port, d }
              }
            }
            return best
          }

          const ghost = (id) => {
            let g = svgEl.querySelector('#' + id)
            if (!g) {
              g = document.createElementNS('http://www.w3.org/2000/svg', 'g')
              g.setAttribute('id', id)
              g.setAttribute('pointer-events', 'none')
              g.innerHTML = '<circle r="0.14" fill="#2FBF71" fill-opacity="0.9" stroke="#FFFFFF"'
                + ' stroke-width="2" vector-effect="non-scaling-stroke"/>'
                + '<line stroke="#2FBF71" stroke-width="1.5" stroke-dasharray="4 3"'
                + ' vector-effect="non-scaling-stroke"/>'
              svgEl.appendChild(g)
            }
            return g
          }

          // Svg user space *is* sheet space with y flipped: the renderer emits
          // (x, pageH - y) for every point, and the viewBox only says which slice
          // of that space is on screen.  Mixing the viewBox origin into this was
          // what made the green drop marker sit 0.25in away from the port it named,
          // so the line never landed where the marker promised.
          const pageH = (current.pageSize && current.pageSize.h) || vb.height
          const toSheet = (clientX, clientY) => ({
            x: vb.x + (clientX - box.left) / scale,
            y: pageH - vb.y - (clientY - box.top) / scale,
          })
          const toViewX = (x) => x
          const toViewY = (y) => pageH - y

          const move = (e) => {
            const world = toSheet(e.clientX, e.clientY)
            const wx = world.x
            const wy = world.y
            const near = nearestPort(wx, wy)
            // 0.25in magnet: close enough to a port and the end snaps there,
            // otherwise the end follows the pointer exactly.  Alt forces a free
            // drop even when a port is under the cursor.
            const magnet = near && Math.sqrt(near.d) <= 0.25 && !e.altKey
            const g = ghost('dshv-drop')
            const circle = g.querySelector('circle')
            const line = g.querySelector('line')
            const px = magnet ? near.port[0] : wx
            const py = magnet ? near.port[1] : wy
            circle.setAttribute('cx', toViewX(px))
            circle.setAttribute('cy', toViewY(py))
            line.setAttribute('x1', toViewX(px))
            line.setAttribute('y1', toViewY(py))
            line.setAttribute('x2', toViewX(wx))
            line.setAttribute('y2', toViewY(wy))
            g.style.display = ''
            circle.setAttribute('fill', magnet ? '#2FBF71' : '#2F6FBF')
            const tip = tipRef.current
            if (tip && tip.parentElement) {
              const host = tip.parentElement.getBoundingClientRect()
              tip.style.display = 'block'
              tip.style.left = `${e.clientX - host.left + 14}px`
              tip.style.top = `${e.clientY - host.top - 30}px`
              const endLabel = which === 'start' ? t('tipNewStart') : t('tipNewEnd')
              tip.textContent = magnet
                ? `${endLabel} → #${near.id} (${near.port[0].toFixed(2)}, ${near.port[1].toFixed(2)})`
                : `${endLabel} ${wx.toFixed(2)}, ${wy.toFixed(2)}${near ? t('tipAltFree') : ''}`
            }
          }

          listenDrag(move, () => {
            const drop = svgEl.querySelector('#dshv-drop')
            if (drop) drop.remove()
            if (tipRef.current) tipRef.current.style.display = 'none'
          }, (e) => {
            if (Math.abs(e.clientX - start.x) + Math.abs(e.clientY - start.y) < 3) return
            const world = toSheet(e.clientX, e.clientY)
            const near = nearestPort(world.x, world.y)
            const snapped = near && Math.sqrt(near.d) <= 0.25 && !e.altKey
            if (snapped) {
              runOp({ action: 'reglue', path: current.path, page: current.page,
                shape_id: shapeId, end: which, to: near.id, x: near.port[0], y: near.port[1] })
              return
            }
            // No port within 0.25in: drop the end exactly where the pointer is and
            // detach its glue, instead of refusing the drag as "no target".
            runOp({ action: 'move_endpoint', path: current.path, page: current.page,
              shape_id: shapeId, end: which, x: world.x, y: world.y })
          })
          return
        }
        const dot = event.target instanceof Element ? event.target.closest('[data-route-handle]') : null
        const band = dot ? null : (event.target instanceof Element ? event.target.closest('[data-route-band]') : null)
        // Grabbing the line BODY translates the whole connector; only the blue dot
        // adjusts a single run.  Previously both fell into the same handler, so a
        // plain click-and-drag on an existing line silently bent it into a jog.
        if (band && !dot) {
          event.preventDefault()
          event.stopPropagation()
          const current = docRef.current
          const svgEl = event.currentTarget.querySelector('svg')
          const id = band.getAttribute('data-route-band')
          const item = current && (current.shapes || []).find((s) => s.id === id)
          const hit = current && svgEl ? sheetOf(current, svgEl, event.clientX, event.clientY) : null
          if (!item || !hit || !svgEl) return
          const b0 = { ...item.bbox }
          const start = { x: event.clientX, y: event.clientY }
          let moved = false
          let dx = 0, dy = 0
          const node = svgEl.querySelector('[data-shape-id="' + id + '"]')
          const move = (e) => {
            dx = (e.clientX - start.x) / hit.scale
            dy = -(e.clientY - start.y) / hit.scale
            if (!moved && Math.hypot(dx, dy) < 0.04) return
            moved = true
            if (node) node.setAttribute('transform', `translate(${dx.toFixed(4)} ${(-dy).toFixed(4)})`)
            const tip = tipRef.current
            if (tip && tip.parentElement) {
              const host = tip.parentElement.getBoundingClientRect()
              tip.style.display = 'block'
              tip.style.left = `${e.clientX - host.left + 14}px`
              tip.style.top = `${e.clientY - host.top - 30}px`
              tip.textContent = `Δ ${dx.toFixed(2)}, ${dy.toFixed(2)} in`
            }
          }
          listenDrag(move, () => {
            if (tipRef.current) tipRef.current.style.display = 'none'
            if (node) node.removeAttribute('transform')
          }, () => {
            if (!moved) return
            runOp({ action: 'move', path: current.path, page: current.page, shape_id: id,
              x: b0.x + dx, y: b0.y + dy })
              .then((state) => { if (state) setDoc(state) })
          })
          return
        }
        const handle = dot
        if (handle) {
          event.preventDefault()
          const current = docRef.current
          const svgEl = event.currentTarget.querySelector('svg')
          if (!current || !svgEl) return
          const box = svgEl.getBoundingClientRect()
          const vb = svgEl.viewBox && svgEl.viewBox.baseVal ? svgEl.viewBox.baseVal : null
          if (!vb || !box.width) return
          const scale = box.width / vb.width
          const start = { x: event.clientX, y: event.clientY }
          const segIndex = Number(handle.getAttribute('data-seg') || 0)
          // Both handles name the connector the same way; the grab band used to read
          // data-route-handle and send shape_id:null, which the engine rejects, so
          // dragging the line itself silently did nothing.
          const shapeId = handle.getAttribute('data-route-band') || handle.getAttribute('data-route-handle')
          let axis = handle.getAttribute('data-axis')
          if (!axis) {
            const item = (current.shapes || []).find((x) => x.id === shapeId)
            const pts0 = (item && item.points && item.points.length >= 2) ? item.points : null
            if (pts0 && pts0[segIndex] && pts0[segIndex + 1]) {
              const a = pts0[segIndex]
              const b2 = pts0[segIndex + 1]
              axis = Math.abs(b2[0] - a[0]) < Math.abs(b2[1] - a[1]) ? 'x' : 'y'
            } else {
              axis = 'y'
            }
          }
          // Alignment assistance for the run being slid: a connector should line up
          // with the edges and centre lines of the shapes around it, exactly like a
          // dragged shape does.  Candidates are the same edges snapEdges collects.
          const item = (current.shapes || []).find((x) => x.id === shapeId)
          const pts0 = (item && item.points && item.points.length >= 2) ? item.points : []
          const seg0 = pts0[segIndex] && pts0[segIndex + 1]
            ? { a: pts0[segIndex], b: pts0[segIndex + 1] } : null
          const cands = snapEdges(item ? item.bbox : null, current.shapes, shapeId)
          const H = current.pageSize ? current.pageSize.h : 0
          const vertical = axis === 'x'
          // The run moves along one axis: horizontal runs slide up/down (their y
          // changes), vertical runs slide sideways (their x changes).
          const baseAt = vertical ? (seg0 ? seg0.a[0] : 0) : (seg0 ? seg0.a[1] : 0)
          let snapped = null
          // Magnetic, not sticky: a run only jumps when a reference line is within
          // SNAP_FINE.  The old 0.35in magnet covered a whole grid cell, so a small
          // drag landed on one of two nearby alignments and felt like two coarse
          // positions instead of a continuous move.  Shift disables the magnet.
          const snapRun = (raw, magnet = true) => {
            snapped = null
            if (!magnet) return raw
            const want = baseAt + raw
            const list = vertical ? cands.xs : cands.ys
            let best = null
            let dist = SNAP_FINE
            for (const v of list) {
              const d = Math.abs(v - want)
              if (d <= dist) { best = v; dist = d }
            }
            if (best === null) return raw
            snapped = best
            return best - baseAt
          }
          const drawSnap = (value) => {
            hideGuide(svgEl, 'dshv-conn-snap')
            if (value === null || !seg0) return
            if (vertical) {
              guideLine(svgEl, 'dshv-conn-snap', value, 0, value, H, '#2F6FBF')
            } else {
              guideLine(svgEl, 'dshv-conn-snap', 0, H - value, current.pageSize.w, H - value, '#2F6FBF')
            }
          }
          const drawSegPreview = (delta) => {
            if (!pts0.length) return
            let el = svgEl.querySelector('#dshv-seg-preview')
            if (!el) {
              el = document.createElementNS('http://www.w3.org/2000/svg', 'polyline')
              el.setAttribute('id', 'dshv-seg-preview')
              el.setAttribute('fill', 'none')
              el.setAttribute('stroke', '#2F6FBF')
              el.setAttribute('stroke-width', '2')
              el.setAttribute('stroke-dasharray', '4 3')
              el.setAttribute('vector-effect', 'non-scaling-stroke')
              el.setAttribute('pointer-events', 'none')
              svgEl.appendChild(el)
            }
            const shiftPt = (pt) => (vertical ? [pt[0] + delta, pt[1]] : [pt[0], pt[1] + delta])
            let nextPts
            if (pts0.length === 2) {
              const [ax, ay] = pts0[0], [bx, by] = pts0[1]
              const horiz = Math.abs(by - ay) <= Math.abs(bx - ax)
              if (horiz) {
                const m1 = ax + (bx - ax) / 3, m2 = ax + (bx - ax) * (2 / 3)
                nextPts = [[ax, ay], [m1, ay], [m1, ay + delta], [m2, ay + delta], [m2, ay], [bx, by]]
              } else {
                const m1 = ay + (by - ay) / 3, m2 = ay + (by - ay) * (2 / 3)
                nextPts = [[ax, ay], [ax, m1], [ax + delta, m1], [ax + delta, m2], [ax, m2], [bx, by]]
              }
            } else if (segIndex === 0) {
              nextPts = [pts0[0], shiftPt(pts0[0]), shiftPt(pts0[1]), ...pts0.slice(2)]
            } else if (segIndex === pts0.length - 2) {
              nextPts = [...pts0.slice(0, segIndex), shiftPt(pts0[segIndex]), shiftPt(pts0[segIndex + 1]), pts0[pts0.length - 1]]
            } else {
              nextPts = [...pts0.slice(0, segIndex), shiftPt(pts0[segIndex]), shiftPt(pts0[segIndex + 1]), ...pts0.slice(segIndex + 2)]
            }
            el.setAttribute('points', nextPts.map((pt) => `${pt[0].toFixed(4)},${(H - pt[1]).toFixed(4)}`).join(' '))
          }
          const move = (e) => {
            const dx = (e.clientX - start.x) / scale
            const dy = (e.clientY - start.y) / scale
            const raw = vertical ? dx : -dy
            const magnet = !e.shiftKey
            const value = snapRun(raw, magnet)
            drawSnap(magnet ? snapped : null)
            drawSegPreview(value)
            const tip = tipRef.current
            if (!tip || !tip.parentElement) return
            const host = tip.parentElement.getBoundingClientRect()
            tip.style.display = 'block'
            tip.style.left = `${e.clientX - host.left + 14}px`
            tip.style.top = `${e.clientY - host.top - 30}px`
            const label = axis === 'y'
              ? t('tipOffsetY', { dy: (-dy).toFixed(3) })
              : t('tipOffsetX', { dx: dx.toFixed(3) })
            tip.textContent = magnet
              ? (snapped !== null ? `${label}   ${t('tipSnap')}` : label)
              : `${label}   ${t('tipFine')}`
          }
          listenDrag(move, () => {
            if (tipRef.current) tipRef.current.style.display = 'none'
            hideGuide(svgEl, 'dshv-conn-snap')
            const pv = svgEl.querySelector('#dshv-seg-preview')
            if (pv) pv.remove()
          }, (e) => {
            const dx = (e.clientX - start.x) / scale
            const dy = (e.clientY - start.y) / scale
            // pick the axis the run itself can move on: horizontal runs slide vertically,
            // vertical runs slide sideways.  Using the raw mouse axis made a horizontal
            // line ignore a sideways drag, which felt like "nothing moves".
            const raw = vertical ? dx : -dy
            const delta = snapRun(raw, !e.shiftKey)
            if (Math.abs(delta) < 0.004) return
            runOp({ action: 'move_segment', path: current.path, page: current.page,
              shape_id: shapeId, index: segIndex, delta })
          })
          return
        }
        const guide = event.target instanceof Element ? event.target.closest('[data-guide]') : null
        if (guide) {
          event.preventDefault()
          event.stopPropagation()
          useGuide(guide.getAttribute('data-guide'))
          return
        }
        const current = docRef.current
        const node = event.target instanceof Element ? event.target.closest('[data-shape-id]') : null
        if (!current || !node) return
        const id = node.getAttribute('data-shape-id')
        const target = current.shapes.find((item) => item.id === id)
        const svg = event.currentTarget.querySelector('svg')
        if (!target || !svg) return
        const box = svg.getBoundingClientRect()
        const vbBox = svg.viewBox && svg.viewBox.baseVal ? svg.viewBox.baseVal : null
        const viewWidth = vbBox ? vbBox.width : 0
        const scale = viewWidth > 0 && box.width > 0 ? box.width / viewWidth : 96
        event.preventDefault()
        const applied = node.getAttribute('transform') || ''
        const matched = /translate\(([-\d.]+)[ ,]+([-\d.]+)\)/.exec(applied)
        dragRef.current = {
          id, node, bbox: target.bbox,
          startX: event.clientX, startY: event.clientY,
          base: matched ? { x: Number(matched[1]), y: Number(matched[2]) } : { x: 0, y: 0 },
          scale, dx: 0, dy: 0, moved: false,
          isConn: !!target.connector,
          cands: (target.connector || target.line) ? null : snapEdges(target.bbox, current.shapes, id),
          svg: svg,
          pageH: current.pageSize ? current.pageSize.h : 0,
          pageW: current.pageSize ? current.pageSize.w : 0,
          onText: event.target instanceof Element && event.target.tagName.toLowerCase() === 'text',
          textNode: event.target instanceof Element && event.target.tagName.toLowerCase() === 'text' ? event.target : null,
        }
        window.addEventListener('pointermove', moveDrag)
        window.addEventListener('pointerup', upDrag)
        // A release outside the window (or an OS-level cancel) used to leave the
        // shape at 0.85 opacity, mid-transform, with a stale selection box.
        window.addEventListener('pointercancel', upDrag)
        window.addEventListener('blur', upDrag)
      }

      // The engine pads the SVG viewBox by 0.25in and may extend it to fit shapes
      // that spill past the page.  The drawing therefore scales by the VIEWBOX
      // size, not by the paper size.  Both the page element and the grid must use
      // that same factor, otherwise cells look square locally but drift against
      // the shapes (and stretch if the viewBox aspect differs from the paper).
      /* ---- render: geometry, grid and the element tree ---- */

      const vb = (() => {
        if (!doc || !doc.svg) return { x: 0, y: 0, w: doc ? doc.pageSize.w : 11, h: doc ? doc.pageSize.h : 8.5 }
        const m = /viewBox="([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)"/.exec(doc.svg)
        return m ? { x: +m[1], y: +m[2], w: +m[3], h: +m[4] }
          : { x: 0, y: 0, w: doc.pageSize.w, h: doc.pageSize.h }
      })()
      const viewRatio = vb.h / vb.w
      const availW = pane.w > 0 ? pane.w - 40 : 0
      const availH = pane.h > 0 ? pane.h - 40 : 0
      const naturalW = doc ? Math.round(vb.w * 96) : 0
      const fitW = availW > 80 ? availW : naturalW
      const fitH = availH > 80 && viewRatio > 0 ? Math.round(availH / viewRatio) : fitW
      const fitBox = doc ? Math.max(120, Math.round(Math.min(fitW, fitH, naturalW))) : 0
      // pageBox is the WIDTH OF THE SVG (viewBox), not the paper width.
      const pageBox = Math.round(fitBox * (zoom ?? 1))
      // Pixels per drawing inch, measured from the SVG, valid on BOTH axes.
      const pxPerIn = pageBox / vb.w
      // One cell is 0.25 drawing inch, using the SAME px/inch as the shapes.
      let gridStepIn = 0.25
      let gridUnit = pxPerIn * gridStepIn
      while (gridUnit < 6 && gridStepIn < 4) {
        gridStepIn *= 2
        gridUnit = pxPerIn * gridStepIn
      }
      while (gridUnit > 48 && gridStepIn > 0.0625) {
        gridStepIn /= 2
        gridUnit = pxPerIn * gridStepIn
      }
      // The grid is a reference, not decoration: at 0.22/0.42 grey it competed
      // with the connector lines drawn over it.  Fine cells also disappear when
      // they would be denser than ~12px, so a zoomed-out map keeps only the 4x
      // rhythm instead of turning into graph paper.
      const showMinorGrid = gridUnit >= 12
      const gridSize = (showMinorGrid
        ? `${gridUnit}px ${gridUnit}px, ${gridUnit}px ${gridUnit}px, `
        : '') + `${gridUnit * 4}px ${gridUnit * 4}px, ${gridUnit * 4}px ${gridUnit * 4}px`
      // A multiple of BOTH the small and the large cell, so extending the grid
      // left/up by this amount keeps every line in phase with the page origin.
      const gridPad = Math.ceil(5000 / (gridUnit * 4)) * (gridUnit * 4)
      const gridLayers = (showMinorGrid ? [
        'linear-gradient(to right, rgba(120,132,150,0.07) 1px, transparent 1px)',
        'linear-gradient(to bottom, rgba(120,132,150,0.07) 1px, transparent 1px)',
      ] : [])
      gridLayers.push(
        'linear-gradient(to right, rgba(120,132,150,0.15) 1px, transparent 1px)',
        'linear-gradient(to bottom, rgba(120,132,150,0.15) 1px, transparent 1px)',
      )
      const gridImage = gridLayers.join(',')

      const pythonBroken = config && config.pythonOk === false
      const nothingOpen = !doc

      return h('div', { className: 'dshv-root', ref: rootRef, tabIndex: 0,
          // Keyboard shortcuts need a focus owner: clicking any control in the
          // panel focuses the root, so keydown targets the panel instead of the
          // host shell.  tabIndex also makes it reachable with Tab.
          onPointerDownCapture: () => { try { rootRef.current && rootRef.current.focus({ preventScroll: true }) } catch (e) { /* ignore */ } },
        },
        h('style', null, CSS),
        h('style', null, CSS_POLISH),
        h('style', null, CSS_FLOAT),
        h('style', null, CSS_REFRESH),
        h('div', { className: 'dshv-head' },
          h('div', { className: 'dshv-headText' },
            h('div', { className: 'dshv-title', title: doc ? doc.path : undefined }, doc ? doc.name : t('title')),
            h('div', { className: 'dshv-sub' },
              doc
                ? `${t('pageOf', { page: doc.page, total: doc.pageCount })} · ${t('shapesCount', { count: doc.shapes.length })}`
                : t('subtitle'))),
          h('div', { className: 'dshv-actions' },
            h('button', { type: 'button',
              className: `dshv-toggle${guideOpen ? ' on' : ''}`,
              title: t('guideOpen'),
              onClick: () => setGuideOpen(true),
            }, '?'),
            h('button', { type: 'button',
              className: `dshv-toggle${treeOpen ? ' on' : ''}`,
              title: t('toggleTree'),
              onClick: () => setTreeOpen((value) => !value),
            }, '☰'),
            h('button', { type: 'button',
              className: 'dshv-toggle' + (inspectorOpen && doc ? ' on' : ''),
              title: doc ? t('toggleInspector') : t('inspectorNeedsDoc'),
              disabled: !doc,
              onClick: () => setInspectorOpen((value) => !value),
            }, '▤'),
            h('span', { className: 'dshv-sep' }),
            h('button', { type: 'button',
              className: 'dshv-switch' + (agentOn && agentLinked ? ' on' : '') + (agentOn && !agentLinked ? ' detached' : ''),
              title: !agentOn ? t('agentTip') : (agentLinked ? t('agentLinkTip') : t('agentDetachedTip')),
              'data-tour': 'agent',
              onClick: toggleAgent,
              style: { width: 'auto', padding: '0 10px', display: 'inline-flex', alignItems: 'center', gap: '6px' },
            },
              h('span', { className: 'dshv-dot' }),
              !agentOn ? t('agentOff') : (agentLinked ? t('agentOn') : t('agentDetached'))),
            h('span', { className: 'dshv-sep' }),
            h(Btn, {
              variant: 'ghost',
              onClick: () => undoTo('undo'),
              title: t('undoHint'),
              disabled: busy || !(doc && doc.canUndo),
            }, String.fromCharCode(8630)),
            h(Btn, {
              variant: 'ghost',
              onClick: () => undoTo('redo'),
              title: t('redoHint'),
              disabled: busy || !(doc && doc.canRedo),
            }, String.fromCharCode(8631)),
            h('span', { className: 'dshv-sep' }),
            doc ? h(Btn, { variant: 'ghost', onClick: exportPng, title: t('exportPng'), disabled: busy }, t('export')) : null,
            h('div', { className: 'dshv-moreWrap' },
              h('button', {
                type: 'button',
                className: `dshv-toggle${moreOpen ? ' on' : ''}`,
                title: t('moreActions'),
                onClick: () => setMoreOpen((v) => !v),
              }, '⋯'),
              moreOpen
                ? h('div', { className: 'dshv-moreMenu' },
                    h('button', { type: 'button', className: 'dshv-moreItem', disabled: !folder,
                      onClick: () => { setMoreOpen(false); loadFolder(folder || folderDraft) } }, t('refresh')),
                    doc ? h('button', { type: 'button', className: 'dshv-moreItem',
                      onClick: () => { setMoreOpen(false); exportSvg() } }, t('exportSvg')) : null,
                    doc ? h('button', { type: 'button', className: 'dshv-moreItem',
                      onClick: () => { setMoreOpen(false); audit() } }, t('validate')) : null,
                    doc ? h('button', { type: 'button', className: 'dshv-moreItem', title: t('fixUnitsTip'),
                      onClick: () => { setMoreOpen(false); runOp({ action: 'normalize', path: doc.path, page: doc.page }) } }, t('fixUnits')) : null)
                : null),
            h(Btn, { variant: doc ? undefined : 'primary', onClick: () => setCreateOpen(true), disabled: !folder && !config?.defaultFolder }, t('newFile')))),
        tabs.length > 1
          ? h('div', { className: 'dshv-docTabs' },
              tabs.map((tab) => h('div', {
                key: tab.path,
                className: 'dshv-docTab' + (tab.path === activePath ? ' active' : ''),
                title: tab.path,
                onClick: () => switchTab(tab.path),
              },
                h('span', { className: 'dshv-docTabName' }, tab.name || tab.path.split(/[\\/]/).pop()),
                h('button', {
                  type: 'button',
                  className: 'dshv-docTabX',
                  title: t('tabClose'),
                  onClick: (event) => { event.stopPropagation(); closeTab(tab.path) },
                }, '\u00D7'))))
          : null,
        h('div', { className: 'dshv-body' },
          h('div', { className: 'dshv-pane dshv-left', style: treeOpen ? undefined : { display: 'none' } },
            h('div', { className: 'dshv-section', 'data-tour': 'folder' },
              h('div', { className: 'dshv-sectionTitle dshv-sectionTitleRow' },
                h('span', null, t('folder')),
                h('button', {
                  type: 'button',
                  className: 'dshv-linkBtn',
                  title: t('followTip'),
                  onClick: () => setFollow(!followWorkspace),
                }, (followWorkspace ? '✓ ' : '') + (followWorkspace ? t('followOn') : t('followOff')))),
              h('div', { className: 'dshv-row' },
                h('input', {
                  className: 'dshv-input',
                  value: folderDraft,
                  spellCheck: false,
                  onChange: (e) => setFolderDraft(e.target.value),
                  onKeyDown: (e) => { if (e.key === 'Enter') openFolderManually(e.currentTarget.value) },
                }),
                h(Btn, { small: true, onClick: chooseFolder, title: t('chooseFolder') }, '…'),
                h(Btn, { small: true, onClick: () => openFolderManually(folderDraft), disabled: filesBusy }, t('openFile')))),
            h('div', { className: 'dshv-tabs' },
              h('button', { type: 'button', className: `dshv-tab${tab === 'shapes' ? ' active' : ''}`, onClick: () => setTab('shapes') },
                `${t('shapes')}${doc ? ` (${doc.shapes.length})` : ''}`),
              h('button', { type: 'button', className: `dshv-tab${tab === 'files' ? ' active' : ''}`, onClick: () => setTab('files') },
                `${t('files')}${files.length ? ` (${files.length})` : ''}`),
              h('button', { type: 'button', className: `dshv-tab${tab === 'pages' ? ' active' : ''}`, onClick: () => setTab('pages') },
                `${t('pages')}${doc && Array.isArray(doc.pages) ? ` (${doc.pages.length})` : ''}`)),
            tab === 'pages'
              ? h('div', { className: 'dshv-files', 'data-tour': 'files' },
                  doc && Array.isArray(doc.pages) && doc.pages.length
                    ? doc.pages.map((page) => h('div', {
                        key: page.index,
                        className: `dshv-file${page.index === doc.page ? ' active' : ''}`,
                        onClick: () => openFile(doc.path, page.index),
                      },
                      h('div', { className: 'dshv-fileName' }, `${page.index}. ${page.name || t('page')}`),
                      h('div', { className: 'dshv-fileMeta' }, `${fmtInches(page.width)}×${fmtInches(page.height)}`)))
                    : h('div', { className: 'dshv-hint', style: { padding: 12 } }, t('noDocBody')))
              : (tab === 'files' || !doc)
                ? h('div', { className: 'dshv-files', 'data-tour': 'files' },
                    filesBusy
                      ? h('div', { className: 'dshv-hint', style: { padding: 12 } }, t('refreshing'))
                      : files.length
                        ? files.map((file) => h('div', {
                            key: file.path,
                            className: `dshv-file${doc && doc.path === file.path ? ' active' : ''}`,
                            onClick: () => { openFile(file.path, 1); setTab('shapes') },
                            title: file.path,
                          },
                          h('div', { className: 'dshv-fileName' }, file.name),
                          h('div', { className: 'dshv-fileMeta' }, `${Math.max(1, Math.round(file.size / 1024))} KB`)))
                        : h('div', { className: 'dshv-hint', style: { padding: 12 } }, filesError || t('noFiles')),
                    h('div', { className: 'dshv-hint', style: { padding: '6px 12px 10px' } }, t('readOnlyHint')))
                : h('div', { className: 'dshv-shapeListWrap', 'data-tour': 'files' },
                    doc.shapes.length > 0
                      ? h('div', { className: 'dshv-shapeFilter' },
                          h('input', {
                            className: 'dshv-input',
                            placeholder: t('filterShapes'),
                            value: shapeFilter,
                            onChange: (e) => setShapeFilter(e.target.value),
                          }),
                          shapeFilter
                            ? h('button', {
                                type: 'button',
                                className: 'dshv-iconBtn',
                                title: t('close'),
                                onClick: () => setShapeFilter(''),
                              }, '✕')
                            : null)
                      : null,
                    h('div', { className: 'dshv-shapeList' },
                      (() => {
                        const q = shapeFilter.trim().toLowerCase()
                        const visible = q
                          ? doc.shapes.filter((item) =>
                              ('#' + item.id).toLowerCase().includes(q)
                              || shapeTitle(item, t).toLowerCase().includes(q)
                              || shapeKindLabel(item, t).toLowerCase().includes(q))
                          : doc.shapes
                        return visible.length
                          ? visible.map((item) => h('div', {
                              key: item.id,
                              className: `dshv-shapeRow${item.id === selected ? ' active' : ''}${item.id === hoveredId ? ' hovered' : ''}`,
                              onPointerEnter: () => setHoveredId(item.id),
                              onPointerLeave: () => setHoveredId((prev) => (prev === item.id ? null : prev)),
                              onClick: () => openSelected(item.id, undefined, { scrollIntoView: true }),
                              title: `${shapeKindLabel(item, t)} #${item.id}`,
                            },
                            h('span', { className: 'dshv-shapeId' }, `#${item.id}`),
                            h('span', { className: 'dshv-shapeText' }, shapeTitle(item, t)),
                            h('span', { className: 'dshv-shapeKind' }, shapeKindLabel(item, t))))
                          : h('div', { className: 'dshv-hint', style: { padding: 12 } }, t('noShapes'))
                      })())),
            h('div', { className: 'dshv-section' },
              h('div', { className: 'dshv-sectionTitle' }, t('tools')),
              h('div', { className: 'dshv-kinds' },
                SHAPE_KINDS.map((item) => h('button', { type: 'button',
                  key: item.kind,
                  title: isZh ? item.zh : item.en,
                  disabled: !doc,
                  // A line is drawn on the canvas instead of being dropped in the
                  // middle of the page as a box: picking the tool arms the canvas,
                  // the next drag decides where it starts and ends.
                  onClick: () => {
                    if (item.kind === 'line') {
                      setTool((v) => (v === 'line' ? 'select' : 'line'))
                      setNotice(t(tool === 'line' ? 'lineToolOff' : 'lineToolOn'))
                      return
                    }
                    addShape(item.kind)
                  },
                  className: 'dshv-kind' + (item.kind === 'line' && tool === 'line' ? ' on' : ''),
                }, h('span', { className: 'dshv-kindGlyph' }, h(KindIcon, { kind: item.kind })), h('span', null, isZh ? item.zh : item.en))))),
            h('div', { className: 'dshv-section' },
              h('button', { type: 'button',
                className: 'dshv-sectionTitle dshv-fold',
                onClick: () => setStencilOpen((v) => !v),
              },
              h('span', { className: 'dshv-foldIcon' }, stencilOpen ? '\u25BE' : '\u25B8'),
              h('span', null, t('stencil'))),
              stencilOpen ? h('div', { className: 'dshv-foldBody' },
              h('div', { className: 'dshv-row dshv-stencilRow' },
                h('input', {
                  className: 'dshv-input',
                  placeholder: t('stencilPlaceholder'),
                  value: stencilPath,
                  onChange: (event) => setStencilPath(event.target.value),
                  onKeyDown: (event) => { if (event.key === 'Enter' && stencilPath.trim()) loadStencil() },
                }),
                h(Btn, { small: true, disabled: !stencilPath.trim(), onClick: loadStencil }, t('load'))),
              stencilError ? h('div', { className: 'dshv-warn' }, stencilError) : null,
              stencilMasters.length
                ? h('div', { className: 'dshv-kinds', style: { marginTop: 8 } },
                    stencilMasters.map((master) => h('button', { type: 'button',
                      key: master.id,
                      className: 'dshv-kind',
                      title: `${master.name} (#${master.id})`,
                      disabled: !doc,
                      onClick: () => insertMaster(master),
                    }, h('span', { className: 'dshv-kindGlyph' }, '\u25C8'), h('span', null, master.name))))
                : h('div', { className: 'dshv-hint', style: { marginTop: 8 } }, t('stencilHint'))) : null)),

          h('div', { className: 'dshv-pane dshv-center', 'data-tour': 'canvas' },
            nothingOpen
              ? h('div', { className: 'dshv-empty' },
                  h('div', { className: 'dshv-emptyCard' },
                    h('div', { className: 'dshv-emptyIcon' }, h(Icon, { size: 28 })),
                    h('h2', null, pythonBroken ? t('pythonSetupTitle') : t('noDocTitle')),
                    h('p', null, pythonBroken ? t('pythonSetupBody') : t('noDocBody')),
                    pythonBroken
                      ? (() => {
                          const installCmd = config?.platform === 'darwin'
                            ? 'brew install python'
                            : (config?.platform === 'linux'
                              ? 'sudo apt install python3'
                              : 'winget install -e --id Python.Python.3.12')
                          return h('div', { className: 'dshv-pyCard' },
                            config?.canAutoInstallPython
                              ? h('div', { className: 'dshv-pyPrimary' },
                                  h(Btn, { variant: 'primary', disabled: pythonSetupBusy, onClick: installPython },
                                    pythonSetupBusy ? t('pythonInstalling') : t('pythonInstallBtn')),
                                  h('div', { className: 'dshv-hint' }, t('pythonInstallHint')))
                              : null,
                            h('div', { className: 'dshv-pyManual' },
                              h('span', { className: 'dshv-hint' }, t('pythonManualLabel')),
                              h('div', { className: 'dshv-pyCmdRow' },
                                h('code', { className: 'dshv-pyCmd' }, installCmd),
                                h(Btn, { small: true, onClick: () => {
                                  if (navigator.clipboard?.writeText) navigator.clipboard.writeText(installCmd).catch(() => {})
                                  setCmdCopied(true)
                                  setTimeout(() => setCmdCopied(false), 1800)
                                } }, cmdCopied ? t('copied') : t('copyCmd'))),
                              h('div', { className: 'dshv-pyLinks' },
                                h('a', { href: 'https://www.python.org/downloads/', target: '_blank', rel: 'noreferrer', className: 'dshv-linkBtn' }, t('pythonDownloadLink')),
                                h(Btn, { small: true, variant: 'ghost', disabled: pythonSetupBusy, onClick: recheckPython },
                                  pythonSetupBusy ? t('pythonRechecking') : t('pythonRecheck')))),
                            pythonSetupMsg ? h('div', { className: 'dshv-warn' }, pythonSetupMsg) : null)
                        })()
                      : null,
                    !guideSeen && !pythonBroken
                      ? h('div', { className: 'dshv-guide' },
                          h('div', { className: 'dshv-guideIntro' }, t('guideIntro')),
                          h('ol', { className: 'dshv-guideList' },
                            GUIDE_STEPS.map((step, index) => h('li', { key: step.title },
                              h('span', { className: 'dshv-guideNum' }, String(index + 1)),
                              h('span', { className: 'dshv-guideStep' },
                                h('span', { className: 'dshv-guideStepTitle' }, t(step.title)),
                                h('span', { className: 'dshv-guideStepBody' }, t(step.body)))))),
                          h('div', { className: 'dshv-guideActions' },
                            h(Btn, { variant: 'primary', small: true, onClick: startTour }, t('tourStart')),
                            h('button', { type: 'button', className: 'dshv-linkBtn', onClick: dismissGuide }, t('guideDismiss'))))
                      : null,
                    h('div', { className: 'dshv-emptyActions' },
                      h(Btn, { variant: 'primary', onClick: () => setCreateOpen(true), disabled: pythonBroken || (!folder && !config?.defaultFolder) }, t('newFile')),
                      h(Btn, { variant: 'ghost', onClick: chooseFolder }, t('chooseFolder'))),
                    h('div', { className: 'dshv-emptyFoot' },
                      h('span', null, 'VSDX'),
                      h('span', null, '·'),
                      h('span', null, t('localOnly')),
                      h('span', null, '·'),
                      h('span', null, t('noVisioNeeded')))))
              : h('div', { className: 'dshv-canvasOuter' },
                  h('div', {
                    className: `dshv-canvasWrap${tool === 'hand' ? ' dshv-hand' : ''}`,
                    ref: canvasBox,
                  },
                    h('div', { className: 'dshv-canvasInner' },
                      h('div', { ref: pageRef, className: 'dshv-page', style: {
                        aspectRatio: `${vb.w} / ${vb.h}`,
                        width: `${pageBox}px`,
                        // The page carries its OWN grid as a CSS background so the
                        // SVG (opaque shape fills) is always painted on top of it.
                        // A separate grid layer only covers the area OUTSIDE the page;
                        // putting it above the svg made grid lines show through nodes.
                        backgroundColor: '#FFFFFF',
                        backgroundImage: showGrid ? gridImage : 'none',
                        backgroundSize: gridSize,
                        // The page box starts at the SVG's (vb.x, vb.y), not at the
                        // drawing origin; without this shift the page net sits 0.25in
                        // off the workspace net at the page border.
                        backgroundPosition: (-vb.x * pxPerIn).toFixed(2) + 'px ' + (-vb.y * pxPerIn).toFixed(2) + 'px',
                        boxShadow: '0 0 0 1.5px rgba(53,86,148,0.75), 0 10px 30px rgba(0,0,0,0.18)',
                        flex: '0 0 auto',
                        maxWidth: 'none',
                      } },

                      showGrid ? h('div', {
                        className: 'dshv-gridLayer',
                        style: {
                          // Anchored INSIDE the page box, so the page's padding is part of
                          // the same coordinate system: the net outside the paper is the
                          // continuation of the net on it, to the pixel.
                          left: `calc(${-gridPad}px + ${(-vb.x * pxPerIn).toFixed(4)}px)`,
                          top: `calc(${-gridPad}px + ${(-vb.y * pxPerIn).toFixed(4)}px)`,
                          width: `calc(100% + ${gridPad * 2}px)`,
                          height: `calc(100% + ${gridPad * 2}px)`,
                          backgroundImage: gridImage,
                          backgroundSize: gridSize,
                          backgroundPosition: `${gridPad}px ${gridPad}px`,
                        },
                      }) : null,
                      h('div', {
                        className: 'dshv-svgHost',
                        onClick: onCanvasClick,
                        onPointerDown: onCanvasPointerDown,
                        onPointerMove: onCanvasPointerMove,
                        onPointerLeave: onCanvasPointerLeave,
                        onContextMenu: (e) => e.preventDefault(),
                        dangerouslySetInnerHTML: { __html: withSelection(doc.svg, shape, doc.pageSize.h, { shapes: doc.shapes, showIds }) },
                        style: { width: '100%', height: '100%' },
                      }),
                      ))),
                  h('div', { className: 'dshv-toolRail' },
                    h('button', { type: 'button',
                      className: `dshv-toolBtn${tool === 'select' ? ' on' : ''}`,
                      title: t('selectTool'),
                      onClick: () => { setTool('select'); setLinkFrom(null) },
                    }, h('svg', { width: 15, height: 15, viewBox: '0 0 16 16', fill: 'none', stroke: 'currentColor', strokeWidth: 1.5, strokeLinejoin: 'round' },
                      h('path', { d: 'M3.5 2.5l8.5 5-4 1.2-1.8 4.3z' }))),
                    h('button', { type: 'button',
                      className: `dshv-toolBtn${tool === 'link' ? ' on' : ''}`,
                      title: t('linkTool'),
                      onClick: () => { setTool((v) => (v === 'link' ? 'select' : 'link')); setLinkFrom(null) },
                    }, h('svg', { width: 15, height: 15, viewBox: '0 0 16 16', fill: 'none', stroke: 'currentColor', strokeWidth: 1.5, strokeLinecap: 'round', strokeLinejoin: 'round' },
                      h('circle', { cx: 3.5, cy: 12.5, r: 1.6 }),
                      h('path', { d: 'M5 12.5h4V3.5h3.5M10.5 1.8l2 1.7-2 1.7' }))),
                    h('button', { type: 'button',
                      className: `dshv-toolBtn${tool === 'line' ? ' on' : ''}`,
                      title: t('addLine'),
                      onClick: () => {
                        setTool((v) => (v === 'line' ? 'select' : 'line'))
                        setLinkFrom(null)
                        setNotice(t(tool === 'line' ? 'lineToolOff' : 'lineToolOn'))
                      },
                    }, h('svg', { width: 15, height: 15, viewBox: '0 0 16 16', fill: 'none', stroke: 'currentColor', strokeWidth: 1.6, strokeLinecap: 'round' },
                      h('line', { x1: 3, y1: 13, x2: 13, y2: 3 }))),
                    h('button', { type: 'button',
                      className: `dshv-toolBtn${tool === 'hand' ? ' on' : ''}`,
                      title: t('handTool'),
                      onClick: () => { setTool((v) => (v === 'hand' ? 'select' : 'hand')); setLinkFrom(null) },
                    }, h('svg', { width: 15, height: 15, viewBox: '0 0 16 16', fill: 'none', stroke: 'currentColor', strokeWidth: 1.5, strokeLinecap: 'round', strokeLinejoin: 'round' },
                      h('path', { d: 'M8 2v12M2 8h12M8 2l-2 2M8 2l2 2M8 14l-2-2M8 14l2-2M2 8l2-2M2 8l2 2M14 8l-2-2M14 8l-2 2' })))),
                  h('div', { className: 'dshv-dragtip', ref: tipRef, style: { display: 'none' } }),
                  h('div', { className: 'dshv-dock' }, h('div', { className: 'dshv-zoom' },
                    h('button', { type: 'button', className: 'dshv-zbtn', title: t('zoomOut'), onClick: () => setZoom((v) => Math.max(0.15, Math.round((v ?? 1) * 0.8 * 1000) / 1000)) }, '\u2212'),
                    h('button', { type: 'button', className: 'dshv-zbtn dshv-zfit', title: t('zoomFit'), onClick: () => setZoom(null) }, zoom ? `${Math.round(zoom * 100)}%` : t('zoomFit')),
                    h('button', { type: 'button', className: 'dshv-zbtn', title: t('zoomIn'), onClick: () => setZoom((v) => Math.min(8, Math.round((v ?? 1) * 1.25 * 1000) / 1000)) }, '+'),
                    h('span', { className: 'dshv-zsep' }),
                    h('button', { type: 'button',
                      className: `dshv-zbtn${showGrid ? ' on' : ''}`,
                      title: t('gridToggle'),
                      onClick: () => setShowGrid((v) => !v),
                    }, t('dockGrid')),
                    h('button', { type: 'button',
                      className: `dshv-zbtn${showIds ? ' on' : ''}`,
                      title: t('idsToggle'),
                      onClick: () => setShowIds((v) => !v),
                    }, t('dockIds')))))),

          h('div', { className: 'dshv-pane dshv-right', style: inspectorOpen && doc ? undefined : { display: 'none' } },
            detail
              ? h(ShapeInspector, {
                  t,
                  doc,
                  shape,
                  detail,
                  onCommitText: commitText,
                  onCommitCell: commitCell,
                  onCommitParagraph: commitParagraph,
                  onAddPort: commitAddPort,
                  onCommitMove: commitMove,
                  onCommitLine: commitLine,
                  onSetProp: setProp,
                  onDelete: removeShape,
                  onConnect: connectTo,
              onRouteStyle: routeStyle, onEndDirection: endDirection,
                  onDeselect: () => setSelected(null),
                })
              : h('div', { className: 'dshv-inspector dshv-inspectorEmpty' },
                  h('div', { className: 'dshv-paneHead' },
                    h('span', { className: 'dshv-paneTitle' }, t('properties'))),
                  h('div', { className: 'dshv-emptySide' },
                    h('div', { className: 'dshv-emptySideCard' },
                      h('div', { className: 'dshv-emptyIcon' }, h(Icon, { size: 20 })),
                      h('div', { className: 'dshv-emptySideTitle' }, doc ? t('selectShape') : t('inspectorEmpty')),
                      doc ? h('div', { className: 'dshv-hint' }, t('selectShapeHint')) : null),
                    doc ? h('div', { className: 'dshv-pageMetaCard' },
                      h('span', { className: 'dshv-pageMetaName' }, doc.pageName || t('page')),
                      h('span', { className: 'dshv-pageMetaStat' },
                        `${fmtInches(doc.pageSize.w)} × ${fmtInches(doc.pageSize.h)} in · ${t('shapesCount', { count: doc.shapes.length })}`)) : null,
                    doc ? h('div', { className: 'dshv-tipsCard' },
                      h('div', { className: 'dshv-sectionTitle' }, t('quickTips')),
                      h('ul', { className: 'dshv-tipsList' },
                        h('li', null, h('span', { className: 'dshv-tipDot' }), t('tipSelect')),
                        h('li', null, h('span', { className: 'dshv-tipDot' }), t('tipConnect')),
                        h('li', null, h('span', { className: 'dshv-tipDot' }), t('tipPan')),
                        h('li', null, h('span', { className: 'dshv-tipDot' }), t('tipKeys')))) : null)))),

        h('div', { className: 'dshv-status' },
          busy ? h('span', { className: 'dshv-row' }, h('span', { className: 'dshv-spinner' }), t('busy')) : null,
          error ? h('span', { className: 'err', title: error },
            h('span', null, '⚠'),
            h('span', { className: 'dshv-errText' }, error),
            h('button', { type: 'button', className: 'dshv-errX', title: t('close'), onClick: () => setError('') }, '✕')) : null,
          !error && notice ? h('span', { className: 'ok' }, notice) : null,
          !error && !notice && !busy ? h('span', { className: 'dshv-statusText', title: doc ? doc.path : undefined }, doc ? doc.path : t('preview')) : null,
          config && config.pythonOk === false ? h('span', { className: 'err' }, t('pythonMissing')) : null,
          doc && Array.isArray(doc.previewGaps) && doc.previewGaps.length
            ? h('span', {
                className: 'warn',
                title: doc.previewGaps.map((gap) => gap.note).join('\n'),
              }, t('previewGaps') + ' ' + doc.previewGaps.map((gap) => gap.kind + '×' + gap.count).join(' '))
            : null,
          configError ? h('span', { className: 'err' }, configError) : null,
          h('span', { className: 'dshv-grow' }),
          h('span', { className: 'dshv-ver', title: 'client build' }, 'v' + CLIENT_BUILD),
          doc ? h('span', { className: 'dshv-badge' }, t('autosave')) : null),

        tourStep >= 0
          ? h('div', { className: 'dshv-tour', onMouseDown: (e) => { if (e.target === e.currentTarget) finishTour() } },
              tourBox
                ? h('div', { className: 'dshv-tourSpot', style: {
                    left: tourBox.left - 4, top: tourBox.top - 4,
                    width: tourBox.width + 8, height: tourBox.height + 8,
                  } })
                : null,
              h('div', { className: 'dshv-tourCard', style: (() => {
                if (!tourBox) return { left: 12, right: 12, bottom: 12 }
                const cardW = Math.min(340, Math.max(240, (tourBox.panelWidth || 640) - 24))
                const target = TOUR_STEPS[tourStep].target
                if (target === 'canvas') {
                  return {
                    left: Math.max(12, Math.round(tourBox.left + (tourBox.width - cardW) / 2)),
                    top: Math.max(12, Math.round(tourBox.top + 28)),
                    width: cardW,
                  }
                }
                if (tourBox.left < 40 && tourBox.width < 280 && tourBox.panelWidth - (tourBox.left + tourBox.width) > cardW + 24) {
                  return {
                    left: Math.round(tourBox.left + tourBox.width + 14),
                    top: Math.max(12, Math.min(tourBox.top, tourBox.panelHeight - 210)),
                    width: cardW,
                  }
                }
                const left = Math.min(Math.max(12, Math.round(tourBox.left)), Math.max(12, (tourBox.panelWidth || 640) - cardW - 12))
                const below = tourBox.top + tourBox.height + 12
                const fits = tourBox.panelHeight - below > 190
                return fits
                  ? { left, width: cardW, top: below }
                  : { left, width: cardW, top: Math.max(12, tourBox.top - 196) }
              })() },
                h('div', { className: 'dshv-tourHead' },
                  h('div', { className: 'dshv-tourProgress' }, t('tourProgress', { n: tourStep + 1 })),
                  h('div', { className: 'dshv-tourDots' },
                    TOUR_STEPS.map((s, idx) => h('span', {
                      key: s.target,
                      className: 'dshv-tourDot' + (idx === tourStep ? ' on' : (idx < tourStep ? ' done' : '')),
                    }))),
                  h('button', { type: 'button', className: 'dshv-iconBtn', title: t('close'), onClick: finishTour }, '✕')),
                h('div', { className: 'dshv-tourTitle' }, t(TOUR_STEPS[tourStep].title)),
                h('div', { className: 'dshv-tourBody' }, t(TOUR_STEPS[tourStep].body)),
                h('div', { className: 'dshv-tourActions' },
                  h('button', { type: 'button', className: 'dshv-linkBtn', onClick: finishTour }, t('tourSkip')),
                  tourStep > 0
                    ? h(Btn, { variant: 'ghost', small: true, onClick: () => goTourStep(tourStep - 1) }, t('tourPrev'))
                    : null,
                  h(Btn, { variant: 'primary', small: true, onClick: tourNext },
                    tourStep === TOUR_STEPS.length - 1 ? t('tourDone') : t('tourNext')))))
          : null,

        createOpen
          ? h(CreateDialog, {
              t,
              initialFolder: folder || folderDraft || config?.defaultFolder || '',
              pickFolder,
              onCancel: () => setCreateOpen(false),
              onCreate: async (payload) => {
                // The host only lets the panel write into folders it has already
                // seen (that is what keeps a script in the page from creating
                // files anywhere on the machine). Listing the target folder first
                // is the user-intent signal, and it also reports a folder that
                // does not exist before we try to draw in it.
                try { await postJson(`${ROUTE}/op`, { action: 'list', dir: payload.dir }) } catch { /* create reports it */ }
                const state = await runOp({ action: 'create', ...payload })
                if (state) {
                  setCreateOpen(false)
                  setFolder(state.folder)
                  setFolderDraft(state.folder)
                  await loadFolder(state.folder)
                  // A new drawing is also a tab: opening it here keeps the tab
                  // bar in step with the canvas (create used to skip the tab).
                  if (state.path) await openFile(state.path, 1)
                }
              },
              error,
            })
          : null,

        guideOpen
          ? h(GuideDialog, {
              t,
              onClose: () => setGuideOpen(false),
              onDismiss: () => { dismissGuide(); setGuideOpen(false) },
              onStart: startTour,
            })
          : null)
    }

    /* ------------------------------------------------------------ inspector */

    function ShapeInspector({ t, doc, shape, detail, onCommitText, onCommitCell, onCommitParagraph, onAddPort, onCommitMove, onCommitLine, onSetProp, onDelete, onConnect, onRouteStyle, onEndDirection, onDeselect }) {
      const [text, setText] = useState(detail.text || '')
      const [propName, setPropName] = useState('')
      const [propValue, setPropValue] = useState('')
      const [connectTarget, setConnectTarget] = useState('')
      const [connectLabel, setConnectLabel] = useState('')
      const textTimer = useRef(null)
      const shapeId = detail.id

      useEffect(() => {
        setText(detail.text || '')
        setPropName('')
        setPropValue('')
        setConnectTarget('')
        setConnectLabel('')
      }, [shapeId])

      // Commit on blur only: a debounce used to fire mid-IME-composition and the
      // controlled textarea then dropped characters while the user was typing.
      const commitText = () => {
        if (text !== (detail.text || '')) onCommitText(text)
      }

      const bbox = shape?.bbox || { x: 0, y: 0, w: 0, h: 0 }
      // A line has no width/height worth editing: show its two end points instead.
      const linePts = (shape && shape.line && shape.points && shape.points.length >= 2) ? shape.points : null
      const page = (doc && doc.pageSize) || { w: 11, h: 8.5 }
      const clampBox = (patch) => {
        const w = Math.min(Math.max(0.05, patch.w ?? bbox.w), page.w)
        const h = Math.min(Math.max(0.05, patch.h ?? bbox.h), page.h)
        return {
          w,
          h,
          x: Math.min(Math.max(0, patch.x ?? bbox.x), Math.max(0, page.w - w)),
          y: Math.min(Math.max(0, patch.y ?? bbox.y), Math.max(0, page.h - h)),
        }
      }
      const outOfPage = bbox.x < -0.001 || bbox.y < -0.001
        || bbox.x + bbox.w > page.w + 0.001 || bbox.y + bbox.h > page.h + 0.001
      const style = detail.style || {}
      const candidates = (doc.shapes || []).filter((item) => item.id !== shapeId && !item.connector)
      const props = Object.entries(detail.props || {})

      const angle = Number((shape && shape.angle) || 0)
      const linePattern = detail.cells && detail.cells.LinePattern != null ? Number(detail.cells.LinePattern) : 1
      const cellNum = (name, fallback) => {
        const raw = detail.cells ? detail.cells[name] : undefined
        const value = Number(raw)
        return Number.isFinite(value) ? value : fallback
      }
      const shadeHex = (hex, factor) => {
        const match = /^#?([0-9a-f]{6})$/i.exec(String(hex || ''))
        if (!match) return '#355694'
        const value = parseInt(match[1], 16)
        const channel = (part) => Math.max(0, Math.min(255, Math.round(part * factor))).toString(16).padStart(2, '0')
        return '#' + channel((value >> 16) & 255) + channel((value >> 8) & 255) + channel(value & 255)
      }
      const fillPattern = cellNum('FillPattern', 1)
      const fillGrad = cellNum('FillGradType', 0)
      const fillMode = fillGrad > 0 ? 'gradient' : (fillPattern === 0 ? 'none' : (fillPattern > 1 ? 'pattern' : 'solid'))
      const shadowType = cellNum('ShapeShdwType', 0)
      const textDirection = cellNum('TextDirection', 0)
      const bulletOn = String((detail.paragraph && detail.paragraph.bullet) || 0) !== '0'
      const meta = [
        '#' + detail.id,
        detail.master || (shape ? shapeKindLabel(shape, t) : ''),
        detail.type,
        shape && shape.connects && shape.connects.length ? '→ ' + shape.connects.map((c) => '#' + c.to).join(', ') : '',
      ].filter(Boolean).join(' · ')

      return h('div', { className: 'dshv-inspector' },
        h('div', { className: 'dshv-inspHead' },
          h('div', { className: 'dshv-inspBadge' }, shape && shape.connector ? '↗' : (shape && shape.line ? '╱' : '▭')),
          h('div', { className: 'dshv-inspTitleWrap' },
            h('div', { className: 'dshv-inspTitle', title: shape ? shapeTitle(shape, t) : '' },
              shape ? shapeTitle(shape, t) : (detail.text || t('unnamed'))),
            h('div', { className: 'dshv-inspMeta', title: meta }, meta)),
          h('button', { type: 'button', className: 'dshv-iconBtn', title: t('deselect'), onClick: onDeselect }, '✕')),

        h('div', { className: 'dshv-section' },
          h('div', { className: 'dshv-sectionTitle' }, t('text')),
          h('textarea', {
            className: 'dshv-input',
            rows: 3,
            value: text,
            placeholder: t('textPlaceholder'),
            onChange: (e) => setText(e.target.value),
            onBlur: commitText,
            onKeyDown: (e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) e.currentTarget.blur() },
          })),

        detail.type === 'Shape' && shape && shape.connector
          ? (() => {
              const isStraight = cellNum('ShapeRouteStyle', 1) === 16
              return h('div', { className: 'dshv-section' },
                h('div', { className: 'dshv-sectionTitle' }, t('route')),
                h('div', { className: 'dshv-miniLabel', style: { marginBottom: 4 } }, t('connStyle')),
                h('div', { className: 'dshv-seg' },
                  h('button', { type: 'button', className: 'dshv-segBtn' + (!isStraight ? ' on' : ''),
                    onClick: () => onCommitCell({ ShapeRouteStyle: 1 }) }, t('routeOrtho')),
                  h('button', { type: 'button', className: 'dshv-segBtn' + (isStraight ? ' on' : ''),
                    onClick: () => onCommitCell({ ShapeRouteStyle: 16 }) }, t('routeStraight'))),
                isStraight ? null : h(React.Fragment, null,
                  h('div', { className: 'dshv-hint' }, t('routeHint')),
                  h('div', { className: 'dshv-routeBlock' },
                    h('div', { className: 'dshv-miniLabel' }, t('startDir')),
                    h('div', { className: 'dshv-seg' },
                      ...[['top', '↑'], ['bottom', '↓'], ['left', '←'], ['right', '→']].map(([dir, glyph]) =>
                        h('button', { key: 'start-' + dir, type: 'button', className: 'dshv-segBtn',
                          title: t('startDir') + ': ' + dir, onClick: () => onEndDirection('start', dir) }, glyph)))),
                  h('div', { className: 'dshv-routeBlock' },
                    h('div', { className: 'dshv-miniLabel' }, t('endDir')),
                    h('div', { className: 'dshv-seg' },
                      ...[['top', '↑'], ['bottom', '↓'], ['left', '←'], ['right', '→']].map(([dir, glyph]) =>
                        h('button', { key: 'end-' + dir, type: 'button', className: 'dshv-segBtn',
                          title: t('endDir') + ': ' + dir, onClick: () => onEndDirection('end', dir) }, glyph)))),
                  h('div', { className: 'dshv-routeAuto' },
                    h(Btn, { small: true, variant: 'ghost', onClick: () => onRouteStyle('auto') }, t('route_auto')))))
            })()
          : null,

        h('div', { className: 'dshv-section' },
          h('div', { className: 'dshv-sectionTitle' }, t('geometry')),
          linePts
            ? h('div', { className: 'dshv-grid2' },
                h(NumberField, { label: 'X1', value: linePts[0][0], onCommit: (v) => onCommitLine([v, linePts[0][1]], [linePts[1][0], linePts[1][1]]) }),
                h(NumberField, { label: 'Y1', value: linePts[0][1], onCommit: (v) => onCommitLine([linePts[0][0], v], [linePts[1][0], linePts[1][1]]) }),
                h(NumberField, { label: 'X2', value: linePts[1][0], onCommit: (v) => onCommitLine([linePts[0][0], linePts[0][1]], [v, linePts[1][1]]) }),
                h(NumberField, { label: 'Y2', value: linePts[1][1], onCommit: (v) => onCommitLine([linePts[0][0], linePts[0][1]], [linePts[1][0], v]) }))
            : h('div', { className: 'dshv-grid2' },
                h(NumberField, { label: t('x'), value: bbox.x, onCommit: (x) => onCommitMove(clampBox({ x })) }),
                h(NumberField, { label: t('y'), value: bbox.y, onCommit: (y) => onCommitMove(clampBox({ y })) }),
                h(NumberField, { label: t('width'), value: bbox.w, onCommit: (w) => onCommitMove(clampBox({ w })) }),
                h(NumberField, { label: t('height'), value: bbox.h, onCommit: (h) => onCommitMove(clampBox({ h })) })),
          linePts ? null : h('div', { className: 'dshv-rotRow' },
            h('span', { className: 'dshv-miniLabel' }, t('rotation')),
            h('div', { className: 'dshv-rotInput' },
              h(NumberField, { hideLabel: true, label: t('rotation'), value: angle, step: 15,
                onCommit: (v) => onCommitMove({ angle: v }) })),
            h(Btn, { small: true, variant: 'ghost', title: '−90°',
              onClick: () => onCommitMove({ angle: ((angle - 90) % 360 + 360) % 360 }) }, '−90°'),
            h(Btn, { small: true, variant: 'ghost', title: '+90°',
              onClick: () => onCommitMove({ angle: (angle + 90) % 360 }) }, '+90°')),
          outOfPage
            ? h('div', { className: 'dshv-warn' },
                h('span', null, t('outOfPage')),
                h(Btn, { small: true, variant: 'ghost', onClick: () => onCommitMove(clampBox({})) }, t('snapBack')))
            : null),

        h('div', { className: 'dshv-section' },
          h('div', { className: 'dshv-sectionTitle' }, t('style')),
          h('label', { className: 'dshv-check', title: t('textBgHint') },
            h('input', {
              type: 'checkbox',
              checked: Number(detail.cells && detail.cells.TextBkgnd ? detail.cells.TextBkgnd : 0) !== 0,
              onChange: (e) => onCommitCell({ TextBkgnd: e.target.checked ? 1 : 0 }),
            }),
            h('span', null, t('textBg'))),
          h('div', { className: 'dshv-subhead' }, t('fillType')),
          h('div', { className: 'dshv-seg' },
            ...[['fillSolid', 'solid'], ['fillGradient', 'gradient'], ['fillPattern', 'pattern'], ['fillNone', 'none']].map(([key, mode]) =>
              h('button', { key: 'fm-' + mode, type: 'button',
                className: 'dshv-segBtn' + (fillMode === mode ? ' on' : ''),
                onClick: () => onCommitCell(mode === 'solid' ? { FillPattern: 1, FillGradType: 0 }
                  : mode === 'none' ? { FillPattern: 0, FillGradType: 0 }
                  : mode === 'gradient' ? { FillGradType: 1, FillGradAngle: cellNum('FillGradAngle', 45), FillPattern: 1, FillBkgnd: shadeHex(style.fill, 0.7) }
                  : { FillPattern: 4, FillGradType: 0 }) }, t(key)))),
          fillMode === 'solid'
            ? h('div', { className: 'dshv-row2' },
                h(ColorField, { label: t('fill'), value: style.fill, onCommit: (v) => onCommitCell({ FillForegnd: v }) }))
            : null,
          fillMode === 'gradient'
            ? h('div', { className: 'dshv-row2' },
                h(ColorField, { label: t('gradientFrom'), value: style.fill, onCommit: (v) => onCommitCell({ FillForegnd: v }) }),
                h(ColorField, { label: t('gradientTo'), value: detail.cells && detail.cells.FillBkgnd, onCommit: (v) => onCommitCell({ FillBkgnd: v }) }),
                h(Field, { label: t('gradientAngle') },
                  h('input', { className: 'dshv-input', type: 'number', step: 15, defaultValue: cellNum('FillGradAngle', 45),
                    key: shapeId + '-grad', onBlur: (e) => { const v = Number(e.target.value); if (Number.isFinite(v)) onCommitCell({ FillGradAngle: v }) },
                    onKeyDown: (e) => { if (e.key === 'Enter') e.currentTarget.blur() } })))
            : null,
          fillMode === 'pattern'
            ? h('div', { className: 'dshv-row2' },
                h('div', { className: 'dshv-seg' },
                  ...[['patternH', 2], ['patternV', 3], ['patternD1', 4], ['patternD2', 5], ['patternGrid', 6]].map(([label, value]) =>
                    h('button', { key: 'fp-' + value, type: 'button',
                      className: 'dshv-segBtn' + (fillPattern === value ? ' on' : ''),
                      onClick: () => onCommitCell({ FillPattern: value }) }, t(label)))),
                h(ColorField, { label: t('fill'), value: style.fill, onCommit: (v) => onCommitCell({ FillForegnd: v }) }),
                h(ColorField, { label: t('patternBack'), value: detail.cells && detail.cells.FillBkgnd, onCommit: (v) => onCommitCell({ FillBkgnd: v }) }))
            : null,
          h(ColorField, { label: t('line'), value: style.line, onCommit: (v) => onCommitCell({ LineColor: v }) }),
          h(Field, { label: t('weight') },
            h('input', {
              className: 'dshv-input',
              type: 'number',
              step: 0.25,
              defaultValue: (() => {
                const weight = Number(style.weight)
                return Number.isFinite(weight) && weight > 0 ? Math.round(weight * 72 * 4) / 4 : 0.75
              })(),
              key: shapeId + '-weight',
              onBlur: (e) => {
                const pt = Number(e.target.value)
                if (Number.isFinite(pt) && pt >= 0) onCommitCell({ LineWeight: pt / 72 })
              },
              onKeyDown: (e) => { if (e.key === 'Enter') e.currentTarget.blur() },
            })),
          h('div', { className: 'dshv-subhead' }, t('linePattern')),
          h('div', { className: 'dshv-seg' },
            ...[['patternSolid', 1], ['patternDash', 2], ['patternDot', 3], ['patternDashDot', 4], ['patternNone', 0]].map(([key, value]) =>
              h('button', { key: 'lp-' + value, type: 'button',
                className: 'dshv-segBtn' + (linePattern === value ? ' on' : ''),
                onClick: () => onCommitCell({ LinePattern: value }) }, t(key))))),

        h('div', { className: 'dshv-section' },
          h('div', { className: 'dshv-sectionTitle' }, t('shadow')),
          h('label', { className: 'dshv-check' },
            h('input', {
              type: 'checkbox',
              checked: shadowType !== 0,
              onChange: (e) => onCommitCell(e.target.checked
                ? { ShapeShdwType: 1, ShdwOffsetX: 0.08, ShdwOffsetY: -0.08, ShdwForegnd: '#404040' }
                : { ShapeShdwType: 0 }),
            }),
            h('span', null, t('shadowOn'))),
          shadowType !== 0
            ? h('div', { className: 'dshv-row2' },
                h(Field, { label: t('shadowX') },
                  h('input', { className: 'dshv-input', type: 'number', step: 0.02, defaultValue: cellNum('ShdwOffsetX', 0.08),
                    key: shapeId + '-sx',
                    onBlur: (e) => { const v = Number(e.target.value); if (Number.isFinite(v)) onCommitCell({ ShdwOffsetX: v }) },
                    onKeyDown: (e) => { if (e.key === 'Enter') e.currentTarget.blur() } })),
                h(Field, { label: t('shadowY') },
                  h('input', { className: 'dshv-input', type: 'number', step: 0.02, defaultValue: cellNum('ShdwOffsetY', -0.08),
                    key: shapeId + '-sy',
                    onBlur: (e) => { const v = Number(e.target.value); if (Number.isFinite(v)) onCommitCell({ ShdwOffsetY: v }) },
                    onKeyDown: (e) => { if (e.key === 'Enter') e.currentTarget.blur() } })),
                h(ColorField, { label: t('shadowColor'), value: detail.cells && detail.cells.ShdwForegnd,
                  onCommit: (v) => onCommitCell({ ShdwForegnd: v }) }))
            : null),

        detail.type === 'Shape' && shape && (shape.line || shape.connector)
          ? h('div', { className: 'dshv-section' },
              h('div', { className: 'dshv-sectionTitle' }, t('junction')),
              h('div', { className: 'dshv-hint' }, t('junctionHint')),
              h(Btn, { small: true, onClick: onAddPort }, t('addJunction')))
          : null,

        h('div', { className: 'dshv-section' },
          h('div', { className: 'dshv-sectionTitle' }, t('textLayout')),
          h('div', { className: 'dshv-seg' },
            h('button', { type: 'button', className: 'dshv-segBtn' + (textDirection === 0 ? ' on' : ''),
              onClick: () => onCommitCell({ TextDirection: 0 }) }, t('horizontalText')),
            h('button', { type: 'button', className: 'dshv-segBtn' + (textDirection !== 0 ? ' on' : ''),
              onClick: () => onCommitCell({ TextDirection: 1 }) }, t('verticalText'))),
          h('label', { className: 'dshv-check' },
            h('input', { type: 'checkbox', checked: bulletOn,
              onChange: (e) => onCommitParagraph(e.target.checked) }),
            h('span', null, t('bullets')))),

        h('div', { className: 'dshv-section' },
          h('div', { className: 'dshv-sectionTitle' }, t('shapeData')),
          props.length
            ? h('div', { className: 'dshv-propList' }, props.map(([name, value]) => h('div', { className: 'dshv-propRow', key: name },
                h('span', { className: 'dshv-propName', title: name }, name),
                h('input', {
                  className: 'dshv-input',
                  defaultValue: value,
                  onBlur: (e) => { if (e.target.value !== value) onSetProp(name, e.target.value) },
                  onKeyDown: (e) => { if (e.key === 'Enter') e.currentTarget.blur() },
                }))))
            : h('div', { className: 'dshv-emptyMini' }, t('noProps')),
          h('div', { className: 'dshv-propAdd' },
            h('input', { className: 'dshv-input', placeholder: t('propName'), value: propName, onChange: (e) => setPropName(e.target.value) }),
            h('input', { className: 'dshv-input', placeholder: t('propValue'), value: propValue, onChange: (e) => setPropValue(e.target.value) }),
            h(Btn, {
              small: true,
              disabled: !propName.trim(),
              onClick: () => {
                onSetProp(propName.trim(), propValue)
                setPropName('')
                setPropValue('')
              },
            }, t('addProp')))),

        h('div', { className: 'dshv-section' },
          h('div', { className: 'dshv-sectionTitle' }, t('connectTo')),
          h('div', { className: 'dshv-row' },
            h('select', {
              className: 'dshv-input',
              value: connectTarget,
              onChange: (e) => setConnectTarget(e.target.value),
            },
            h('option', { value: '' }, '—'),
            candidates.map((item) => h('option', { key: item.id, value: item.id }, '#' + item.id + ' ' + shapeTitle(item, t)))),
            h(Btn, { small: true, disabled: !connectTarget, onClick: () => onConnect(connectTarget, connectLabel) }, t('connect'))),
          h('input', {
            className: 'dshv-input',
            style: { marginTop: 6 },
            placeholder: t('connectLabel'),
            value: connectLabel,
            onChange: (e) => setConnectLabel(e.target.value),
          })),

        h('div', { className: 'dshv-section dshv-sectionDanger' },
          h('div', { className: 'dshv-dangerRow' },
            h('span', { className: 'dshv-hint' }, t('deleteHint')),
            h(Btn, { small: true, variant: 'danger', onClick: onDelete }, t('deleteShape')))))

    }

    /* --------------------------------------------------------------- dialog */

    /**
     * The onboarding dialog: the same four steps as the empty-state card, plus the
     * shortcuts, reachable at any time from the "?" button in the header.
     */
    function GuideDialog({ t, onClose, onDismiss, onStart }) {
      return h('div', { className: 'dshv-overlayDialog', onMouseDown: (e) => { if (e.target === e.currentTarget) onClose() } },
        h('div', { className: 'dshv-dialog dshv-guideDialog' },
          h('div', { className: 'dshv-dialogHead' },
            h('h3', null, t('guideTitle')),
            h('button', { type: 'button', className: 'dshv-iconBtn', title: t('close'), onClick: onClose }, '✕')),
          h('p', { className: 'dshv-guideIntro' }, t('guideIntro')),
          h('ol', { className: 'dshv-guideList' },
            GUIDE_STEPS.map((step, index) => h('li', { key: step.title },
              h('span', { className: 'dshv-guideNum' }, String(index + 1)),
              h('span', { className: 'dshv-guideStep' },
                h('span', { className: 'dshv-guideStepTitle' }, t(step.title)),
                h('span', { className: 'dshv-guideStepBody' }, t(step.body)))))),
          h('div', { className: 'dshv-shortcuts' }, t('guideShortcuts')),
          h('div', { className: 'dshv-dialogActions' },
            h('button', { type: 'button', className: 'dshv-linkBtn', style: { marginRight: 'auto', marginTop: 0 }, onClick: onDismiss }, t('guideDismiss')),
            h(Btn, { variant: 'ghost', onClick: onClose }, t('guideClose')),
            h(Btn, { variant: 'primary', onClick: onStart }, t('tourStart')))))
    }

    function CreateDialog({ t, initialFolder, pickFolder, onCancel, onCreate, error }) {
      const [name, setName] = useState('drawing')
      const [sizeId, setSizeId] = useState('a4l')
      const [customW, setCustomW] = useState('11')
      const [customH, setCustomH] = useState('8.5')
      const [title, setTitle] = useState('')
      const [folder, setFolder] = useState(initialFolder || '')
      const [busy, setBusy] = useState(false)

      const submit = async () => {
        const preset = SIZES.find((item) => item.id === sizeId)
        const width = preset ? preset.w : Number(customW)
        const height = preset ? preset.h : Number(customH)
        if (!Number.isFinite(width) || !Number.isFinite(height) || width <= 0 || height <= 0) return
        setBusy(true)
        try {
          await onCreate({ dir: folder, name: name.trim() || 'drawing', width, height, title: title.trim() })
        } finally {
          setBusy(false)
        }
      }

      return h('div', { className: 'dshv-overlayDialog', onMouseDown: (e) => { if (e.target === e.currentTarget) onCancel() } },
        h('div', { className: 'dshv-dialog', onKeyDown: (e) => { if (e.key === 'Enter' && !busy && folder && e.target.tagName !== 'BUTTON') { e.preventDefault(); submit() } } },
          h('h3', null, t('createTitle')),
          h(Field, { label: t('createName') },
            h('input', { className: 'dshv-input', value: name, onChange: (e) => setName(e.target.value), autoFocus: true })),
          h('div', { className: 'dshv-hint', style: { margin: '-2px 0 8px 82px' } }, t('createNameHint')),
          h(Field, { label: t('createPage') },
            h('select', { className: 'dshv-input', value: sizeId, onChange: (e) => setSizeId(e.target.value) },
              SIZES.map((item) => h('option', { key: item.id, value: item.id }, t(item.label))),
              h('option', { value: 'custom' }, t('createCustom')))),
          sizeId === 'custom'
            ? h('div', { className: 'dshv-row', style: { marginLeft: 82, marginBottom: 6 } },
                h('input', { className: 'dshv-input', type: 'number', value: customW, onChange: (e) => setCustomW(e.target.value) }),
                h('span', { className: 'dshv-hint' }, '×'),
                h('input', { className: 'dshv-input', type: 'number', value: customH, onChange: (e) => setCustomH(e.target.value) }))
            : null,
          h(Field, { label: t('createTitleField') },
            h('input', { className: 'dshv-input', value: title, onChange: (e) => setTitle(e.target.value) })),
          h('div', { className: 'dshv-hint', style: { margin: '-2px 0 8px 82px' } }, t('createTitleHint')),
          h(Field, { label: t('createIn') },
            h('input', { className: 'dshv-input', value: folder, onChange: (e) => setFolder(e.target.value) }),
            h(Btn, {
              small: true,
              onClick: async () => {
                const picked = await pickFolder()
                if (picked) setFolder(picked)
              },
            }, '…')),
          error ? h('div', { className: 'dshv-hint', style: { color: 'var(--dsw-alias-state-error-primary)', marginTop: 8 } }, error) : null,
          h('div', { className: 'dshv-dialogActions' },
            h(Btn, { variant: 'ghost', onClick: onCancel }, t('cancel')),
            h(Btn, { variant: 'primary', disabled: busy || !folder, onClick: submit }, t('create')))))
    }

    /* ------------------------------------------------------------------ css */

    const FLOAT_GEOM = 'dsh-visio.float.geom.v2'

    /** First-open size: wide enough for tree + canvas + inspector, and for the
     *  onboarding card to breathe (it used to be 66% of the viewport, which
     *  squeezed that card into an unreadable column). */
    function defaultFloatGeom() {
      const vw = window.innerWidth || 1280
      const vh = window.innerHeight || 800
      const w = Math.min(1560, Math.max(980, Math.round(vw * 0.78)))
      const h = Math.min(1000, Math.max(640, Math.round(vh * 0.86)))
      return { x: Math.max(12, vw - w - 16), y: 56, w, h }
    }

    const CSS_REFRESH = `
/* ---- visual refresh: quieter chrome, one primary action, calmer list ---- */
/* DSH's brand primary is a NEUTRAL (near-black in light mode, near-white in
   dark), so anything that should stay blue must use the link token.  One local
   alias keeps that decision in a single place. */
.dshv-root{position:relative}
/* Every portal root of the plugin (panel, floating canvas, orb, tour, dialogs) needs the same
   derived tokens: they are position:fixed siblings, not children of .dshv-root. */
.dshv-root,.dshv-float,.dshv-fab,.dshv-overlayDialog,.dshv-tour{/* Inherit only paper + ink from DSH; derive the rest so a washed-out host theme cannot flatten the UI */
  --dshv-paper:var(--dsw-alias-bg-base, #ffffff);
  --dshv-surface:var(--dsw-alias-bg-layer-1, #ffffff);
  --dshv-ink:var(--dsw-alias-label-primary, #18181b);
  --dshv-ink-2:color-mix(in srgb, var(--dshv-ink) 68%, var(--dshv-paper));
  --dshv-ink-3:color-mix(in srgb, var(--dshv-ink) 46%, var(--dshv-paper));
  --dshv-sidebar:color-mix(in srgb, var(--dshv-ink) 3.5%, var(--dshv-surface));
  --dshv-surface-2:color-mix(in srgb, var(--dshv-ink) 6.5%, var(--dshv-surface));
  --dshv-hover:color-mix(in srgb, var(--dshv-ink) 6%, transparent);
  --dshv-border:color-mix(in srgb, var(--dshv-ink) 14%, var(--dshv-surface));
  --dshv-border-strong:color-mix(in srgb, var(--dshv-ink) 24%, var(--dshv-surface));
  --dshv-accent:var(--dsw-alias-link, #2563eb);
  --dshv-accent-soft:color-mix(in srgb, var(--dshv-accent) 12%, transparent);
  --dshv-accent-line:color-mix(in srgb, var(--dshv-accent) 35%, transparent)}
.dshv-docTabs{display:flex;align-items:stretch;gap:2px;padding:0;overflow-x:auto;overflow-y:hidden;flex:0 0 auto;
  background:var(--dshv-surface-2);border-bottom:1px solid var(--dshv-border);
  scrollbar-width:thin}
.dshv-docTab{display:flex;align-items:center;gap:6px;max-width:220px;padding:7px 10px 6px 14px;
  font-size:11.5px;color:var(--dshv-ink-2);cursor:pointer;white-space:nowrap;
  border-right:1px solid var(--dshv-border);border-bottom:2px solid transparent}
.dshv-docTab:hover{color:var(--dshv-ink);background:var(--dshv-surface)}
.dshv-docTab.active{color:var(--dshv-ink);font-weight:600;background:var(--dshv-surface);
  border-bottom-color:var(--dshv-accent)}
.dshv-docTabName{overflow:hidden;text-overflow:ellipsis}
.dshv-docTabX{width:16px;height:16px;flex:0 0 16px;display:flex;align-items:center;justify-content:center;
  border:0;border-radius:4px;background:transparent;color:inherit;font:inherit;font-size:12px;line-height:1;
  cursor:pointer;padding:0;opacity:.6}
.dshv-docTabX:hover{opacity:1;background:var(--dshv-surface-2)}
.dshv-head{min-height:52px;padding:8px 14px;gap:12px;background:var(--dshv-surface);
  border-bottom:1px solid var(--dshv-border)}
.dshv-title{font-size:13px;font-weight:600;line-height:1.25}
.dshv-sub{font-size:11px;line-height:1.3;margin-top:1px;color:var(--dshv-ink-2)}
.dshv-actions{gap:4px;min-width:0}
.dshv-moreWrap{position:relative;display:inline-flex}
.dshv-moreMenu{position:absolute;top:calc(100% + 6px);right:0;min-width:148px;padding:5px;border-radius:10px;
  background:var(--dshv-paper);border:1px solid var(--dshv-border-strong);
  box-shadow:0 12px 32px rgba(15,23,42,.14),0 2px 6px rgba(15,23,42,.06);z-index:30;display:flex;flex-direction:column;gap:2px}
.dshv-moreItem{display:flex;align-items:center;width:100%;height:30px;padding:0 10px;border:0;border-radius:6px;
  background:transparent;color:var(--dshv-ink);font:inherit;font-size:12px;text-align:left;cursor:pointer;white-space:nowrap}
.dshv-moreItem:hover:not(:disabled){background:var(--dshv-surface-2)}
.dshv-moreItem:disabled{opacity:.45;cursor:default}
.dshv-actions .dshv-sep{width:1px;height:18px;background:var(--dshv-border);margin:0 4px;flex:0 0 1px}
.dshv-btn{height:28px;padding:0 9px;border-radius:6px;font-size:12px;font-weight:500}
.dshv-btn.ghost{color:var(--dshv-ink-2)}
.dshv-btn.ghost:hover{background:var(--dshv-surface-2);color:var(--dshv-ink)}
.dshv-btn.primary{font-weight:600;box-shadow:0 1px 1px rgba(0,0,0,.08)}
.dshv-toggle{width:28px;height:28px;border-radius:6px;font-size:13px;color:var(--dshv-ink-2)}
.dshv-toggle:hover{background:var(--dshv-surface-2);color:var(--dshv-ink)}
.dshv-toggle.on{background:var(--dshv-surface-2);color:var(--dshv-ink)}
/* the agent switch is a status pill, not a button: it reads as "on/off" at a glance */
.dshv-switch{display:inline-flex;align-items:center;gap:6px;height:28px;padding:0 10px;border-radius:999px;
  border:1px solid var(--dshv-border);background:transparent;color:var(--dshv-ink-2);
  font:inherit;font-size:11.5px;font-weight:600;cursor:pointer;white-space:nowrap}
.dshv-switch .dshv-dot{width:7px;height:7px;border-radius:50%;background:var(--dshv-border-strong)}
.dshv-switch.on{border-color:var(--dshv-accent-line);background:var(--dshv-accent-soft);color:var(--dshv-accent)}
.dshv-switch.on .dshv-dot{background:var(--dshv-accent)}
.dshv-switch.detached{border-color:color-mix(in srgb,var(--dsw-alias-state-warn-primary,#B26A00) 45%,transparent);
  background:color-mix(in srgb,var(--dsw-alias-state-warn-primary,#B26A00) 10%,transparent);
  color:var(--dsw-alias-state-warn-primary,#B26A00)}
.dshv-switch.detached .dshv-dot{background:var(--dsw-alias-state-warn-primary,#B26A00)}
.dshv-switch:hover{background:var(--dshv-surface-2)}
/* list rows: tint instead of a solid blue block, so the tree stays readable */
.dshv-file.active{background:var(--dshv-accent-soft);color:var(--dshv-ink);
  box-shadow:inset 2px 0 0 var(--dshv-accent)}
.dshv-file.active .dshv-fileMeta{color:var(--dshv-ink-2)}
.dshv-sectionTitle{font-size:10.5px;letter-spacing:.08em;margin-bottom:8px}
.dshv-left .dshv-section{padding:10px 14px}
.dshv-field{margin-bottom:8px}
.dshv-input{height:27px}
/* status bar: the error is a dismissible chip, not a red line that never clears */
.dshv-status{min-height:32px;padding:5px 46px 5px 14px}
.dshv-status .ok{display:inline-flex;align-items:center;gap:6px;max-width:72%;padding:2px 8px;border-radius:6px;
  background:color-mix(in srgb, var(--dsw-alias-state-success-primary,#16a34a) 10%, transparent);
  border:1px solid color-mix(in srgb, var(--dsw-alias-state-success-primary,#16a34a) 26%, transparent);
  color:var(--dsw-alias-state-success-primary,#16a34a);font-weight:500;
  overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.dshv-status .ok::before{content:'';width:6px;height:6px;border-radius:50%;flex:0 0 6px;
  background:var(--dsw-alias-state-success-primary,#16a34a)}
.dshv-status .warn{display:inline-flex;align-items:center;gap:6px;max-width:72%;padding:3px 8px;border-radius:6px;
  background:color-mix(in srgb, var(--dsw-alias-state-warn-primary,#B26A00) 10%, transparent);
  border:1px solid color-mix(in srgb, var(--dsw-alias-state-warn-primary,#B26A00) 28%, transparent);
  color:var(--dsw-alias-state-warn-primary,#B26A00)}
.dshv-status .err{display:inline-flex;align-items:center;gap:6px;max-width:72%;padding:3px 8px;border-radius:6px;
  background:rgba(229,72,77,.08);border:1px solid rgba(229,72,77,.22)}
.dshv-status .dshv-errText{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.dshv-status .dshv-errX{display:inline-flex;align-items:center;justify-content:center;width:16px;height:16px;border:0;
  border-radius:4px;background:transparent;color:inherit;cursor:pointer;font-size:11px;line-height:1;padding:0}
.dshv-status .dshv-errX:hover{background:rgba(229,72,77,.16)}

/* ---- empty state: a real landing card instead of centred body copy ---- */
.dshv-empty{display:flex;flex:1;align-items:center;justify-content:center;padding:28px;text-align:center;
  color:var(--dshv-ink-2);min-height:0}
.dshv-emptyCard{display:flex;flex-direction:column;align-items:center;box-sizing:border-box;width:min(430px,100%);min-width:320px;
  padding:30px 28px 24px;border:1px solid var(--dshv-border);border-radius:14px;
  background:var(--dshv-surface);box-shadow:0 1px 2px rgba(0,0,0,.04),0 12px 32px rgba(0,0,0,.05)}
.dshv-emptyIcon{display:flex;align-items:center;justify-content:center;width:58px;height:58px;
  border-radius:16px;margin-bottom:14px;color:var(--dshv-accent);
  background:var(--dshv-accent-soft);
  border:1px solid var(--dshv-accent-line)}
.dshv-empty h2{font-size:16px;font-weight:600;color:var(--dshv-ink);margin:0 0 6px}
.dshv-empty p{margin:0;max-width:340px;font-size:12px;line-height:1.65}
.dshv-emptyActions{display:flex;align-items:center;gap:8px;margin-top:18px}
.dshv-emptyActions .dshv-btn{height:30px;padding:0 14px}
.dshv-emptyFoot{display:flex;align-items:center;gap:8px;margin-top:18px;font-size:10.5px;
  color:var(--dshv-ink-2);opacity:.8}
.dshv-emptySide{display:flex;flex-direction:column;padding:14px;gap:12px}
.dshv-emptySideCard{display:flex;flex-direction:column;align-items:center;text-align:center;padding:18px 14px;
  border-radius:10px;border:1px solid var(--dshv-border);background:var(--dshv-surface)}
.dshv-emptySideCard .dshv-emptyIcon{width:38px;height:38px;border-radius:10px;margin-bottom:10px}
.dshv-emptySideTitle{font-size:12.5px;font-weight:600;color:var(--dshv-ink);margin-bottom:4px;line-height:1.4}
.dshv-emptySideCard .dshv-hint{max-width:240px}
.dshv-pageMetaCard{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:9px 12px;
  border-radius:8px;border:1px solid var(--dshv-border);background:var(--dshv-surface-2);font-size:11.5px}
.dshv-pageMetaName{font-weight:600;color:var(--dshv-ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.dshv-pageMetaStat{color:var(--dshv-ink-2);font-variant-numeric:tabular-nums;white-space:nowrap}
.dshv-tipsCard{padding:11px 12px;border-radius:8px;border:1px solid var(--dshv-border);background:var(--dshv-paper)}
.dshv-tipsList{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:7px}
.dshv-tipsList li{display:flex;align-items:center;gap:8px;font-size:11.5px;color:var(--dshv-ink-2);line-height:1.4}
.dshv-tipDot{width:5px;height:5px;border-radius:50%;flex:0 0 5px;background:var(--dshv-accent);opacity:.7}

/* ---- onboarding: a four-step card on first run, re-opened from the "?" ---- */
.dshv-guide{margin-top:16px;padding:14px 16px;box-sizing:border-box;width:100%;max-width:380px;
  border:1px solid var(--dshv-border);border-radius:10px;background:var(--dshv-surface-2);
  text-align:left}
.dshv-guideIntro{margin:0 0 10px;max-width:none;font-size:11.5px;line-height:1.5;
  color:var(--dshv-ink-2)}
.dshv-guideList{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:9px}
.dshv-guideList li{display:flex;gap:9px;align-items:flex-start}
.dshv-guideNum{display:flex;align-items:center;justify-content:center;width:18px;height:18px;flex:0 0 18px;
  border-radius:50%;font-size:10.5px;font-weight:600;color:var(--dshv-accent);
  background:var(--dshv-accent-soft)}
.dshv-guideStep{display:flex;flex-direction:column;gap:2px;min-width:0}
.dshv-guideStepTitle{font-size:12px;font-weight:600;line-height:1.3;color:var(--dshv-ink)}
.dshv-guideStepBody{font-size:11.5px;line-height:1.55;color:var(--dshv-ink-2)}
.dshv-linkBtn{margin-top:10px;padding:0;border:0;background:none;font:inherit;font-size:11px;
  cursor:pointer;color:var(--dshv-accent);text-decoration:underline;text-underline-offset:2px}
.dshv-guideDialog{width:470px}
.dshv-guideDialog h3{margin:0 0 6px}
.dshv-shortcuts{margin-top:12px;padding:8px 10px;border-radius:8px;background:var(--dshv-surface-2);
  border:1px solid var(--dshv-border);font-size:11px;line-height:1.6;color:var(--dshv-ink-2)}

/* ---- design tokens: one scale for radius, type, control height, elevation ----
   The panel grew through three stylesheets; these tokens are the vocabulary the
   normalisation block below uses, so a button, an input and a tab agree. */
.dshv-root,.dshv-float{
  --dshv-radius-sm:4px; --dshv-radius-md:6px; --dshv-radius-lg:8px;
  --dshv-font-xs:10.5px; --dshv-font-sm:11.5px; --dshv-font-md:12.5px; --dshv-font-lg:14px;
  --dshv-control-h:28px; --dshv-gap:8px;
  --dshv-shadow-1:0 1px 2px rgba(0,0,0,.05);
  --dshv-shadow-2:0 1px 3px rgba(0,0,0,.08);
}
.dshv-btn,.dshv-input,.dshv-toggle,.dshv-switch,.dshv-tab{height:var(--dshv-control-h)}
.dshv-btn,.dshv-input,.dshv-toggle{border-radius:var(--dshv-radius-sm)}
.dshv-btn,.dshv-input,.dshv-fileName,.dshv-shapeRow{font-size:var(--dshv-font-sm)}
.dshv-sectionTitle,.dshv-paneTitle{font-size:var(--dshv-font-xs)}
.dshv-title{font-size:var(--dshv-font-lg)}
.dshv-sub{font-size:var(--dshv-font-sm)}
.dshv-emptyCard,.dshv-dialog,.dshv-tourCard{border-radius:var(--dshv-radius-lg);box-shadow:var(--dshv-shadow-2)}
.dshv-emptyIcon{border-radius:var(--dshv-radius-lg)}
.dshv-btn.primary,.dshv-fab.active{color:var(--dsw-alias-label-on-color,#fff)}
/* A floating window can be narrower than the panel's three panes: drop the
   inspector first, then the file tree, so the canvas (and the onboarding card)
   keeps the room instead of being squeezed into a column. Scoped to the float so
   the sidebar keeps its tree at any width. */
.dshv-floatBody{container-type:inline-size}
@container (max-width: 880px){ .dshv-floatBody .dshv-right{display:none} }
@container (max-width: 620px){ .dshv-floatBody .dshv-left{display:none} }

/* one focus ring everywhere, instead of the browser default plus two overrides */
.dshv-root :focus-visible,.dshv-float :focus-visible{outline:2px solid var(--dshv-accent);outline-offset:1px}
.dshv-input:focus,.dshv-input:focus-visible{outline:none;border-color:var(--dshv-accent)}
/* the floating bar uses the same accent as the panel (it used a darker blue) */
.dshv-fab{--dshv-accent:var(--dsw-alias-link,#4176E6)}
.dshv-guideActions{display:flex;align-items:center;gap:12px;margin-top:12px}
.dshv-pyCard{width:100%;margin-top:12px;padding:12px 14px;border-radius:var(--dshv-radius-md);
  background:var(--dshv-surface-2);border:1px solid var(--dshv-border);text-align:left;
  display:flex;flex-direction:column;gap:10px;box-sizing:border-box}
.dshv-pyPrimary{display:flex;flex-direction:column;align-items:flex-start;gap:6px}
.dshv-pyManual{display:flex;flex-direction:column;gap:6px;padding-top:8px;border-top:1px solid var(--dshv-border)}
.dshv-pyCmdRow{display:flex;align-items:center;gap:6px}
.dshv-pyCmd{flex:1;min-width:0;padding:4px 8px;border-radius:4px;background:var(--dshv-paper);
  border:1px solid var(--dshv-border);font:11.5px ui-monospace,Consolas,monospace;color:var(--dshv-ink);
  overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.dshv-pyLinks{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-top:2px}
.dshv-sectionTitleRow{display:flex;align-items:center;justify-content:space-between;gap:8px}
.dshv-sectionTitleRow .dshv-linkBtn{margin:0;padding:1px 6px;font-size:10px;font-weight:600;
  text-transform:none;letter-spacing:0;text-decoration:none;white-space:nowrap;
  color:var(--dshv-accent);background:var(--dshv-accent-soft);
  border:1px solid var(--dshv-accent-line);border-radius:var(--dshv-radius-sm)}
.dshv-sectionTitleRow .dshv-linkBtn:hover{background:var(--dshv-accent-soft);border-color:var(--dshv-accent)}
.dshv-guideActions .dshv-linkBtn{margin-top:0}

/* ---- guided tour: a spotlight over the control each step talks about ---- */
.dshv-tour{position:absolute;inset:0;z-index:40}
.dshv-tourSpot{position:absolute;border-radius:8px;border:2px solid var(--dshv-accent);
  box-shadow:0 0 0 9999px rgba(9,11,16,.45);pointer-events:none;transition:all .18s ease}
.dshv-tourCard{position:absolute;box-sizing:border-box;max-width:calc(100% - 24px);padding:14px 16px;
  border-radius:10px;background:var(--dshv-paper);border:1px solid var(--dshv-border-strong);
  box-shadow:0 18px 40px rgba(0,0,0,.24)}
.dshv-tourHead{display:flex;align-items:center;gap:8px;margin-bottom:6px}
.dshv-tourProgress{font-size:10.5px;font-weight:600;letter-spacing:.04em;text-transform:uppercase;
  color:var(--dshv-accent);margin:0}
.dshv-tourDots{display:flex;align-items:center;gap:4px;margin-right:auto}
.dshv-tourDot{width:6px;height:6px;border-radius:50%;background:var(--dshv-border-strong)}
.dshv-tourDot.done{background:var(--dshv-accent-line)}
.dshv-tourDot.on{width:14px;border-radius:999px;background:var(--dshv-accent)}
.dshv-dialogHead{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:6px}
.dshv-dialogHead h3{margin:0}
.dshv-foldBody{margin-top:10px}
.dshv-stencilRow{gap:8px}
.dshv-pane.dshv-left .dshv-shapeListWrap{flex:0 0 auto;display:flex;flex-direction:column}
.dshv-shapeRow:hover,.dshv-shapeRow.hovered{background:var(--dshv-surface-2)}
.dshv-shapeRow.hovered:not(.active){box-shadow:inset 2px 0 0 var(--dshv-accent-line)}
.dshv-shapeRow.active{border-left-color:var(--dsw-accent);background:var(--dshv-accent-soft)}
.dshv-shapeFilter{display:flex;align-items:center;gap:4px;padding:6px 10px 4px}
.dshv-shapeFilter .dshv-input{height:24px;font-size:11.5px}
.dshv-stencilRow .dshv-btn{flex-shrink:0;min-width:48px;padding:0 10px}
.dshv-tourTitle{font-size:13px;font-weight:600;color:var(--dshv-ink);margin-bottom:4px}
.dshv-tourBody{font-size:11.5px;line-height:1.55;color:var(--dshv-ink-2)}
.dshv-tourActions{display:flex;align-items:center;gap:8px;margin-top:12px}
.dshv-tourActions .dshv-linkBtn{margin-top:0;margin-right:auto}

/* ---- inspector: sticky shape header, two-column numbers, segmented pickers ---- */
.dshv-right{scrollbar-gutter:stable;background:var(--dshv-surface-2)}
.dshv-inspector{display:flex;flex-direction:column;flex:1;min-height:0;padding-bottom:12px}
.dshv-inspector .dshv-section{margin:8px 10px 0;border:1px solid var(--dshv-border);border-radius:9px;
  background:var(--dshv-paper);padding:10px 12px}
.dshv-inspector .dshv-sectionDanger{border-color:color-mix(in srgb,var(--dsw-alias-state-error-primary,#E5484D) 22%,var(--dshv-border))}
.dshv-colorGroup{margin-bottom:8px}
.dshv-colorGroup .dshv-field{margin-bottom:4px}
.dshv-swatches{display:flex;align-items:center;gap:5px;padding-left:68px}
.dshv-swatchDot{width:16px;height:16px;padding:0;border-radius:4px;border:1px solid var(--dshv-border-strong);cursor:pointer;flex:0 0 16px;transition:transform .1s}
.dshv-swatchDot:hover{transform:scale(1.15)}
.dshv-swatchDot.on{outline:2px solid var(--dshv-accent);outline-offset:1px}
.dshv-inspHead{position:sticky;top:0;z-index:4;display:flex;align-items:center;gap:9px;padding:10px 12px;
  background:var(--dshv-surface);border-bottom:1px solid var(--dshv-border)}
.dshv-inspBadge{display:flex;align-items:center;justify-content:center;width:30px;height:30px;flex:0 0 30px;
  border-radius:8px;font-size:15px;color:var(--dshv-accent);background:var(--dshv-accent-soft)}
.dshv-inspTitleWrap{flex:1;min-width:0}
.dshv-inspTitle{font-size:12.5px;font-weight:600;color:var(--dshv-ink);
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.dshv-inspMeta{font-size:10.5px;color:var(--dshv-ink-2);margin-top:1px;
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.dshv-iconBtn{display:flex;align-items:center;justify-content:center;width:24px;height:24px;flex:0 0 24px;
  border:0;border-radius:6px;background:transparent;color:var(--dshv-ink-2);
  font:inherit;font-size:12px;line-height:1;cursor:pointer;padding:0}
.dshv-iconBtn:hover{background:var(--dshv-surface-2);color:var(--dshv-ink)}
.dshv-paneHead{display:flex;align-items:center;height:36px;flex:0 0 36px;padding:0 14px;
  background:var(--dshv-surface);border-bottom:1px solid var(--dshv-border)}
.dshv-paneTitle{font-size:10.5px;font-weight:600;letter-spacing:.08em;text-transform:uppercase;
  color:var(--dshv-ink-2)}
.dshv-grid2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px 10px}
.dshv-colLabel{font-size:10px;color:var(--dshv-ink-2);margin-bottom:3px;line-height:1.2;
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.dshv-rotRow{display:flex;align-items:center;gap:6px;margin-top:9px}
.dshv-rotRow .dshv-miniLabel{min-width:0;flex:0 0 auto}
.dshv-rotInput{width:82px;flex:0 0 82px}
.dshv-rotRow .dshv-btn{height:26px;padding:0 7px}
.dshv-subhead{font-size:10px;font-weight:600;letter-spacing:.06em;color:var(--dshv-ink-2);
  margin:10px 0 5px}
.dshv-seg{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr);gap:2px;padding:2px;border-radius:7px;
  background:var(--dshv-surface-2);border:1px solid var(--dshv-border);margin-bottom:8px}
.dshv-row2{margin-top:4px}
.dshv-segBtn{height:24px;min-width:0;border:0;border-radius:5px;background:transparent;color:var(--dshv-ink-2);
  font:inherit;font-size:10.5px;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;padding:0 2px}
.dshv-segBtn:hover{color:var(--dshv-ink)}
.dshv-segBtn.on{background:var(--dshv-paper);color:var(--dshv-ink);font-weight:600;
  box-shadow:0 1px 2px rgba(0,0,0,.10)}
.dshv-routeBlock{margin-bottom:8px}
.dshv-routeBlock .dshv-miniLabel{display:block;margin-bottom:4px}
.dshv-routeAuto{display:flex;justify-content:flex-end;margin-top:2px}
.dshv-emptyMini{padding:9px;border:1px dashed var(--dshv-border-strong);border-radius:7px;
  font-size:11px;color:var(--dshv-ink-2);text-align:center}
.dshv-propList{margin-bottom:2px}
.dshv-propRow:hover .dshv-propName{color:var(--dshv-ink)}
.dshv-propAdd{display:flex;gap:6px;align-items:center;margin-top:8px}
.dshv-propAdd .dshv-btn{flex-shrink:0}
.dshv-status .dshv-ver,.dshv-status .dshv-badge{flex-shrink:0}
@container (max-width: 720px){ .dshv-status .dshv-shortcutHint{display:none} }
.dshv-sectionDanger{border-bottom:0}
.dshv-dangerRow{display:flex;align-items:center;justify-content:space-between;gap:10px}
.dshv-dangerRow .dshv-hint{max-width:165px}
`;
    const CSS_FLOAT = `
/* the floating window and its orb sit outside .dshv-root: same accent alias here */
.dshv-float,.dshv-fab{--dshv-accent:var(--dsw-alias-link, #4176E6);
  --dshv-accent-soft:color-mix(in srgb, var(--dshv-accent) 12%, transparent);
  --dshv-accent-line:color-mix(in srgb, var(--dshv-accent) 35%, transparent)}
.dshv-fab{pointer-events:auto;position:fixed;z-index:2147482000;display:flex;align-items:center;gap:8px;
  padding:8px 13px;border-radius:22px;background:var(--dshv-paper,#ffffff);color:var(--dshv-ink,#18181b);
  border:1px solid var(--dshv-border-strong);box-shadow:0 4px 16px rgba(15,23,42,.12),0 1px 3px rgba(15,23,42,.08);
  cursor:pointer;font-size:12px;font-weight:600;font-family:inherit;user-select:none;
  transition:width 160ms cubic-bezier(0.2, 0.8, 0.2, 1),border-color 140ms ease,box-shadow 140ms ease,background-color 140ms ease}
.dshv-fab:hover{border-color:var(--dshv-accent-line);box-shadow:0 8px 24px rgba(15,23,42,.16),0 2px 6px rgba(15,23,42,.08)}
.dshv-fab:focus-visible{outline:2px solid var(--dshv-accent);outline-offset:2px}
.dshv-fab .dshv-fabIcon{display:flex;flex:none;color:var(--dshv-accent);transition:color 140ms ease}
.dshv-fab.active{background:var(--dshv-accent);color:#fff;border-color:transparent;box-shadow:0 8px 24px rgba(65,118,230,.32)}
.dshv-fab.active .dshv-fabIcon{color:#fff}
.dshv-float{pointer-events:auto;position:fixed;z-index:2147482100;display:flex;flex-direction:column;background:var(--dshv-paper,#ffffff);
  border:1px solid var(--dshv-border-strong);border-radius:12px;overflow:hidden;
  box-shadow:0 24px 60px rgba(0,0,0,.26), 0 2px 8px rgba(0,0,0,.12)}
.dshv-floatBar{height:34px;flex:0 0 34px;display:flex;align-items:center;justify-content:space-between;gap:8px;
  padding:0 6px 0 12px;background:var(--dshv-surface-2,#f4f5f7);border-bottom:1px solid var(--dshv-border,#e5e7eb);
  cursor:move;user-select:none;touch-action:none}
.dshv-floatTitle{font-size:12px;font-weight:600;color:var(--dshv-ink);overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
.dshv-floatClose{width:24px;height:24px;border:0;border-radius:6px;background:transparent;color:var(--dshv-ink-2);
  font-size:16px;line-height:1;cursor:pointer}
.dshv-floatClose:hover{background:var(--dshv-surface);color:var(--dshv-ink)}
.dshv-floatBtns{display:flex;align-items:center;gap:2px}
.dshv-floatBody{flex:1;min-height:0;overflow:hidden;display:flex}
.dshv-floatBody > .dshv-root{flex:1;min-width:0;height:100%}
.dshv-floatMove{position:absolute;left:0;top:50%;transform:translateY(-50%);width:6px;height:56px;
  display:flex;align-items:center;justify-content:center;font-size:0;line-height:1;
  color:var(--dshv-ink-2);opacity:0;cursor:move;user-select:none;touch-action:none;
  border-radius:0 6px 6px 0;transition:opacity .12s ease}
.dshv-float:hover .dshv-floatMove{opacity:.6}
.dshv-floatMove:hover{opacity:1;background:var(--dshv-accent)}
.dshv-floatGrip{position:absolute;right:0;bottom:0;width:16px;height:16px;cursor:nwse-resize;touch-action:none;
  display:flex;align-items:flex-end;justify-content:flex-end;padding:2px;color:var(--dshv-ink-3)}
.dshv-floatGrip:hover{color:var(--dshv-ink)}
.dshv-svgHost [data-shape-id]{cursor:move}
.dshv-svgHost .dshv-portDot:hover{fill:#1B4F8F;r:.095}
.dshv-svgHost [data-shape-id].dshv-dropTarget>*:first-child{stroke:var(--dshv-accent);stroke-width:.028}
.dshv-hand .dshv-svgHost [data-shape-id],.dshv-hand .dshv-svgHost{cursor:grab}
/* The toolbar lives in its own row under the canvas instead of floating over the
   page: a floating bar sat on the drawing and could swallow clicks meant for a
   connector handle near the bottom edge. */
.dshv-toolRail{position:absolute;left:12px;top:12px;z-index:8;display:flex;flex-direction:column;gap:3px;padding:4px;
  border-radius:10px;background:var(--dshv-paper);border:1px solid var(--dshv-border-strong);
  box-shadow:0 4px 14px rgba(0,0,0,.10)}
.dshv-toolBtn{width:30px;height:30px;padding:0;border:1px solid transparent;border-radius:7px;background:transparent;
  color:var(--dshv-ink-2);cursor:pointer;display:flex;align-items:center;justify-content:center}
.dshv-toolBtn:hover{background:var(--dshv-surface-2);color:var(--dshv-ink)}
.dshv-toolBtn.on{background:var(--dshv-accent-soft);color:var(--dshv-accent);border-color:var(--dshv-accent-line)}
.dshv-dock{flex:0 0 auto;display:flex;align-items:center;justify-content:center;
  padding:8px 14px 10px;background:var(--dshv-surface-2);border-top:1px solid var(--dshv-border)}
.dshv-zoom{display:inline-flex;align-items:center;gap:2px;padding:3px 4px;border-radius:10px;
  background:var(--dshv-paper);border:1px solid var(--dshv-border-strong);box-shadow:0 2px 10px rgba(0,0,0,.08)}
.dshv-zbtn{min-width:28px;height:26px;padding:0 8px;border:1px solid transparent;border-radius:7px;background:transparent;cursor:pointer;
  color:var(--dshv-ink);font-size:12px;font-weight:500;font-family:inherit;display:inline-flex;align-items:center;justify-content:center}
.dshv-zbtn:hover{background:var(--dshv-surface-2)}
.dshv-zbtn.on{background:var(--dshv-accent-soft);color:var(--dsw-accent);border-color:var(--dshv-accent-line);font-weight:600}
.dshv-zbtn.on:hover{background:var(--dshv-accent-soft)}
.dshv-zfit{min-width:52px}
.dshv-kinds{display:grid;grid-template-columns:repeat(3,1fr);gap:5px;margin-top:6px}
.dshv-fold{display:flex;align-items:center;justify-content:flex-start;gap:6px;width:100%;border:none;background:none;padding:0;margin-bottom:0;cursor:pointer;font-family:inherit;text-align:left}
.dshv-foldIcon{font-size:9px;color:var(--dshv-ink-2)}
.dshv-kind{display:flex;flex-direction:column;align-items:center;gap:2px;padding:5px 2px;border-radius:7px;
  border:1px solid var(--dshv-border);background:var(--dshv-paper);cursor:pointer;
  color:var(--dshv-ink-2);font-size:10.5px;font-family:inherit;line-height:1.1}
.dshv-kind:hover:not(:disabled){border-color:var(--dshv-accent);color:var(--dshv-ink)}
.dshv-kind:disabled{opacity:.45;cursor:default}
.dshv-kind.on{border-color:var(--dshv-accent);background:var(--dshv-accent-soft);color:var(--dshv-ink)}
.dshv-kindGlyph{display:inline-flex;align-items:center;justify-content:center;height:16px;font-size:15px;line-height:1;color:var(--dshv-ink)}
.dshv-dragtip{position:absolute;pointer-events:none;z-index:6;padding:3px 8px;border-radius:6px;
  background:var(--dsw-alias-bg-overlay);border:1px solid var(--dshv-border-strong);font-size:11px;
  color:var(--dshv-ink);box-shadow:0 2px 8px rgba(0,0,0,.16);white-space:nowrap}
.dshv-toggle{width:26px;height:26px;border-radius:6px;border:1px solid var(--dshv-border);background:var(--dshv-paper);
  color:var(--dshv-ink-2);cursor:pointer;font-size:13px;line-height:1;padding:0;
  transition:background-color .12s ease,border-color .12s ease,color .12s ease}
.dshv-toggle:hover{background:var(--dshv-surface-2);border-color:var(--dshv-border-strong);color:var(--dshv-ink)}
/* Active reads as state, not as a different texture: the same white chip with the accent tint */
.dshv-toggle.on{background:var(--dshv-accent-soft);border-color:var(--dshv-accent-line);color:var(--dshv-accent)}
.dshv-toggle.on:hover{background:var(--dshv-accent-soft);border-color:var(--dshv-accent)}
.dshv-toggle:disabled{opacity:.48;cursor:default}
`

    const BUBBLE_POS = 'dsh-visio.bubble.pos.v1'
    const FAB_POS_LEGACY = 'dsh-visio.fab.pos.v1'
    const BUBBLE_SIZE = 44
    const BUBBLE_GAP_RIGHT = 24
    const BUBBLE_GAP_BOTTOM = 96      // clear of the corner other overlays park in
    const TOP_SAFE = 56               // stay below the host chrome

    /* ------------------------------------------------- floating canvas window */

    function FloatingVisio(props) {
      const { t } = props
      const [open, setOpen] = useState(false)
      // Three-state orb: round ball -> hover capsule ->
      // click opens the floating window.  The position is stored as a viewport
      // FRACTION (not pixels), so CSS resolves it on every layout: shrinking or
      // growing the DSH window keeps the ball in the same relative place and it
      // never gets squeezed into the bottom-right corner on top of other balls.
      const loadBubblePos = () => {
        try {
          const saved = store.json(BUBBLE_POS)
          if (saved && Number.isFinite(saved.fx) && Number.isFinite(saved.fy)) {
            return { fx: Math.min(1, Math.max(0, saved.fx)), fy: Math.min(1, Math.max(0, saved.fy)) }
          }
          const legacy = store.json(FAB_POS_LEGACY)
          if (legacy && Number.isFinite(legacy.x) && Number.isFinite(legacy.y)) {
            return {
              fx: Math.min(1, Math.max(0, legacy.x / Math.max(1, window.innerWidth))),
              fy: Math.min(1, Math.max(0, legacy.y / Math.max(1, window.innerHeight))),
            }
          }
        } catch (err) { /* ignore */ }
        return {
          fx: 1 - (BUBBLE_SIZE + BUBBLE_GAP_RIGHT) / Math.max(1, window.innerWidth),
          fy: 1 - (BUBBLE_SIZE + BUBBLE_GAP_BOTTOM) / Math.max(1, window.innerHeight),
        }
      }
      const [bubble, setBubble] = useState(loadBubblePos)
      const bubbleRef = useRef(bubble)
      bubbleRef.current = bubble
      const [peek, setPeek] = useState(false)
      const [capsuleW, setCapsuleW] = useState(160)
      const hoverTimer = useRef(0)
      const measureRef = useRef(null)
      const clampBubble = (px) => ({
        x: Math.min(Math.max(8, px.x), Math.max(8, window.innerWidth - BUBBLE_SIZE - 8)),
        y: Math.min(Math.max(TOP_SAFE, px.y), Math.max(TOP_SAFE, window.innerHeight - BUBBLE_SIZE - 8)),
      })
      const toFraction = (px) => ({
        fx: Math.min(1, Math.max(0, px.x / Math.max(1, window.innerWidth))),
        fy: Math.min(1, Math.max(0, px.y / Math.max(1, window.innerHeight))),
      })
      const clearHover = () => {
        if (hoverTimer.current) { clearTimeout(hoverTimer.current); hoverTimer.current = 0 }
      }
      const bubbleEnter = () => {
        // Touch devices have no hover phase; a tap goes straight to the window.
        if (typeof window.matchMedia === 'function' && window.matchMedia('(hover: none)').matches) return
        clearHover()
        setPeek(true)
      }
      const bubbleLeave = () => {
        clearHover()
        hoverTimer.current = setTimeout(() => setPeek(false), 200)
      }
      useEffect(() => () => clearHover(), [])
      // Size the capsule to its content instead of a fixed width with dead space.
      useEffect(() => {
        const node = measureRef.current
        if (node === null) return
        const width = node.getBoundingClientRect().width
        if (width > 0) setCapsuleW(Math.ceil(width + 28))
      }, [])
      const startBubbleDrag = (event) => {
        if (event.button !== 0) return
        event.preventDefault()
        const origin = {
          x: bubbleRef.current.fx * window.innerWidth,
          y: bubbleRef.current.fy * window.innerHeight,
        }
        const start = { x: event.clientX, y: event.clientY, from: origin, moved: false, current: origin }
        const move = (e) => {
          const dx = e.clientX - start.x
          const dy = e.clientY - start.y
          // 4px dead zone: drag the ball vs. open the window.
          if (!start.moved && Math.hypot(dx, dy) > 4) start.moved = true
          if (!start.moved) return
          start.current = clampBubble({ x: start.from.x + dx, y: start.from.y + dy })
          setBubble(toFraction(start.current))
        }
        const up = () => {
          window.removeEventListener('pointermove', move)
          window.removeEventListener('pointerup', up)
          window.removeEventListener('pointercancel', up)
          window.removeEventListener('blur', up)
          if (!start.moved) { setOpen((value) => !value); return }
          store.set(BUBBLE_POS, JSON.stringify(toFraction(start.current)))
        }
        window.addEventListener('pointermove', move)
        window.addEventListener('pointerup', up)
        window.addEventListener('pointercancel', up)
        window.addEventListener('blur', up)
      }

      const [geom, setGeom] = useState(() => {
        let saved = null
        saved = store.json(FLOAT_GEOM)
        if (saved && Number(saved.w) >= 360 && Number(saved.h) >= 280) return saved
        return defaultFloatGeom()
      })
      const geomRef = useRef(geom)
      const remember = (next) => {
        geomRef.current = next
        setGeom(next)
        store.set(FLOAT_GEOM, JSON.stringify(next))
      }
      const track = (event, build) => {
        if (event.button !== 0) return
        // Buttons inside the bar keep their own click: preventDefault() on pointerdown
        // would swallow the following click event.
        if (event.target instanceof Element && event.target.closest('button')) return
        event.preventDefault()
        event.stopPropagation()
        const start = { x: event.clientX, y: event.clientY, geom: geomRef.current }
        const move = (e) => remember(build(start, e))
        const up = () => {
          window.removeEventListener('pointermove', move)
          window.removeEventListener('pointerup', up)
          window.removeEventListener('pointercancel', up)
          window.removeEventListener('blur', up)
        }
        window.addEventListener('pointermove', move)
        window.addEventListener('pointerup', up)
        window.addEventListener('pointercancel', up)
        window.addEventListener('blur', up)
      }
      const [restoreGeom, setRestoreGeom] = useState(null)
      const maximize = () => {
        const vw = window.innerWidth || 1280
        const vh = window.innerHeight || 800
        if (!restoreGeom) {
          setRestoreGeom(geomRef.current)
          remember({ x: 18, y: 48, w: vw - 36, h: vh - 66 })
        } else {
          remember(restoreGeom)
          setRestoreGeom(null)
        }
      }
      const clampGeom = (g) => {
        const vw = window.innerWidth || 1280
        const vh = window.innerHeight || 800
        // keep the title bar (and its close button) inside the viewport at all times,
        // and never let the window slide under the app chrome
        const w = Math.min(Math.max(360, g.w), vw - 16)
        const h = Math.min(Math.max(280, g.h), vh - 16)
        return {
          w,
          h,
          x: Math.min(Math.max(8, g.x), Math.max(8, vw - Math.min(w, 220) - 8)),
          y: Math.min(Math.max(48, g.y), vh - 56),
        }
      }
      const resetGeom = () => {
        remember(clampGeom(defaultFloatGeom()))
        setRestoreGeom(null)
      }

      useEffect(() => {
        if (!open) return undefined
        const fixed = clampGeom(geomRef.current)
        if (fixed.x !== geomRef.current.x || fixed.y !== geomRef.current.y
            || fixed.w !== geomRef.current.w || fixed.h !== geomRef.current.h) {
          remember(fixed)
        }
        const onKey = (event) => {
          if (event.key === 'Escape') setOpen(false)
        }
        const onWinResize = () => remember(clampGeom(geomRef.current))
        window.addEventListener('resize', onWinResize)
        window.addEventListener('keydown', onKey)
        return () => {
          window.removeEventListener('keydown', onKey)
          window.removeEventListener('resize', onWinResize)
        }
      }, [open])
      const startDrag = (event) => track(event, (start, e) => clampGeom({
        ...start.geom,
        x: start.geom.x + e.clientX - start.x,
        y: start.geom.y + e.clientY - start.y,
      }))
      const startResize = (event) => track(event, (start, e) => ({
        ...start.geom,
        w: Math.max(360, Math.min(window.innerWidth - 16, start.geom.w + e.clientX - start.x)),
        h: Math.max(280, Math.min(window.innerHeight - 16, start.geom.h + e.clientY - start.y)),
      }))

      // Expand towards the side that has room: when the ball sits near the right
      // edge, anchor its RIGHT edge so the capsule grows leftwards; otherwise
      // keep the left edge and grow rightwards.
      const bubblePxX = bubble.fx * window.innerWidth
      const roomRight = window.innerWidth - (bubblePxX + BUBBLE_SIZE) - 8
      const growLeft = roomRight < capsuleW - BUBBLE_SIZE
      const bubbleX = growLeft
        ? { right: Math.max(8, roomRight) + 'px', left: 'auto' }
        : { left: `clamp(8px, ${(bubble.fx * 100).toFixed(3)}%, calc(100% - ${BUBBLE_SIZE + 8}px))`, right: 'auto' }

      return h(React.Fragment, null,
        h('style', null, CSS_FLOAT),
        h('button', {
          type: 'button',
          className: open ? 'dshv-fab active' : 'dshv-fab',
          'aria-label': t('nav'),
          'aria-expanded': peek ? 'true' : 'false',
          title: t('floatTip'),
          onPointerEnter: bubbleEnter,
          onPointerLeave: bubbleLeave,
          onFocus: bubbleEnter,
          onBlur: bubbleLeave,
          onPointerDown: startBubbleDrag,
          onClick: (event) => { if (event.detail === 0) setOpen((value) => !value) },
          style: {
            position: 'fixed',
            ...bubbleX,
            top: `clamp(${TOP_SAFE}px, ${(bubble.fy * 100).toFixed(3)}%, calc(100% - ${BUBBLE_SIZE + 8}px))`,
            width: peek ? capsuleW : BUBBLE_SIZE,
            height: BUBBLE_SIZE,
            display: 'flex',
            alignItems: 'center',
            justifyContent: peek ? 'flex-start' : 'center',
            gap: '8px',
            padding: peek ? '0 14px' : '0',
            borderRadius: '22px',
            cursor: 'pointer',
            overflow: 'hidden',
            whiteSpace: 'nowrap',
            zIndex: 2147482000,
            touchAction: 'none',
            userSelect: 'none',
            fontFamily: 'inherit',
            fontSize: '12px',
            fontWeight: 600,
          },
        },
          h('span', { className: 'dshv-fabIcon' }, h(Icon, { size: 19 })),
          h('span', {
            ref: measureRef,
            'aria-hidden': 'true',
            style: { position: 'absolute', left: '-9999px', top: 0, display: 'flex', alignItems: 'center', gap: '8px', whiteSpace: 'nowrap', pointerEvents: 'none' },
          },
            h(Icon, { size: 19 }),
            h('span', { style: { fontSize: '12px', fontWeight: 600 } }, t('nav')),
            h('svg', { width: 12, height: 12, viewBox: '0 0 12 12', fill: 'none', stroke: 'currentColor', strokeWidth: 1.6, strokeLinecap: 'round', strokeLinejoin: 'round' },
              h('path', { d: 'M4.5 2.5L8 6 4.5 9.5' }))),
          h('span', {
            style: { display: peek ? 'flex' : 'none', alignItems: 'center', gap: '5px', pointerEvents: 'none' },
          },
            h('span', { style: { fontSize: '12px', fontWeight: 600 } }, t('nav')),
            h('svg', { width: 12, height: 12, viewBox: '0 0 12 12', fill: 'none', stroke: 'currentColor', strokeWidth: 1.6, strokeLinecap: 'round', strokeLinejoin: 'round', style: { opacity: 0.7 } },
              h('path', { d: 'M4.5 2.5L8 6 4.5 9.5' }))),
        ),
        open
          ? h('div', { className: 'dshv-float', style: { left: geom.x, top: geom.y, width: geom.w, height: geom.h } },
              h('div', { className: 'dshv-floatBar', onPointerDown: startDrag, onDoubleClick: maximize },
                h('span', { className: 'dshv-floatTitle' }, t('floatTitle')),
                h('div', { className: 'dshv-floatBtns' },
                  h('button', { type: 'button',
                    className: 'dshv-floatClose',
                    title: t('floatReset'),
                    onClick: (event) => { event.stopPropagation(); resetGeom() },
                  }, '\u2316'),
                  h('button', { type: 'button',
                    className: 'dshv-floatClose',
                    title: t('floatClose'),
                    onClick: (event) => { event.stopPropagation(); setOpen(false) },
                  }, '\u00d7'))),
              h('div', { className: 'dshv-floatBody' }, h(VisioPanel, props)),
              h('div', { className: 'dshv-floatMove', title: t('floatMove'), onPointerDown: startDrag },
                '\u22ee\u22ee'),
              h('div', { className: 'dshv-floatGrip', onPointerDown: startResize },
            h('svg', { width: 12, height: 12, viewBox: '0 0 12 12', fill: 'none', stroke: 'currentColor',
              strokeWidth: 1.3, strokeLinecap: 'round', 'aria-hidden': 'true' },
              h('path', { d: 'M11 4.4 4.4 11' }),
              h('path', { d: 'M11 8.4 8.4 11' }))))
          : null)
    }

    return {

      inject: ['slots', 'locale'],
      apply(ctx) {
        ctx.effect(() => ctx.locale.register(NS, { zh, en }), `${NS}: dictionaries`)
        const t = ctx.locale.bind(NS)

        const pickFolder = async () => {
          const uiWorkspace = ctx.get('uiWorkspace')
          if (uiWorkspace && typeof uiWorkspace.pickDirectory === 'function') {
            return await uiWorkspace.pickDirectory()
          }
          return null
        }

        ctx.slots.inject('main', () => ctx.slots.inject('sidebar.panellist', () => {
          const stopMain = ctx.slots.register({
            name: 'main',
            key: PANEL_ID,
            locale: NS,
            inject: () => ({ t, pickFolder }),
          }, VisioPanel)
          let stopIcon
          try {
            stopIcon = ctx.slots.register({
              name: 'sidebar.panellist',
              id: PANEL_ID,
              order: 33,
              label: () => t('nav'),
              locale: NS,
            }, VisioIcon)
          } catch (error) {
            stopMain?.()
            throw error
          }
          return () => {
            stopIcon?.()
            stopMain?.()
          }
        }))

        ctx.slots.inject('shell.overlay', () => ctx.slots.register({
          name: 'shell.overlay',
          id: 'dsh-visio-float',
          order: 40,
          locale: NS,
          inject: () => ({ t, pickFolder }),
        }, FloatingVisio))
      },
    }
  },
})
