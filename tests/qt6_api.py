"""PyQt6 as far as the Mapper uses it: where each class lives and its scoped enums.

The single description of PyQt6 for the tests. tests/fakeqt.py installs exactly this
(each class only in its own module, each enum only under its scoped name, as a
real Python enum), and tests/test_qt6.py checks the app's source against it.

Written from the Qt 6 and PyQt6 documentation. A name missing here makes the tests
fail, which is the point: add it only after checking it in the Qt 6 docs.

PyQt6 enums are Python enums and are not ints, except the few marked IntEnum or
IntFlag below: those are the ones PyQt6 makes comparable with ints, because Qt
hands them back as plain ints (QKeyEvent.key(), QDialog.exec(), QMessageBox.exec()).
"""

# --------------------------------------------------------------------------
# Modules
# --------------------------------------------------------------------------

MODULES = {
    "QtCore": """
        Qt QObject QEvent QTimer QElapsedTimer QPoint QPointF QRect QRectF QSize QSizeF
        QMargins QByteArray QBuffer QIODevice QIODeviceBase QMimeData QUrl QCoreApplication
        QThread QDateTime QLocale QSettings QStandardPaths QFile QDir QFileInfo QMetaObject
        QAbstractNativeEventFilter QVariantAnimation QPropertyAnimation QEasingCurve
        pyqtSignal pyqtSlot pyqtProperty QT_VERSION QT_VERSION_STR PYQT_VERSION_STR
        """,
    "QtGui": """
        QAction QActionGroup QShortcut QBrush QColor QConicalGradient QLinearGradient
        QRadialGradient QGradient QCursor QDesktopServices QFont QFontMetrics QFontMetricsF
        QFontDatabase QFontInfo QGuiApplication QIcon QImage QKeySequence QPainter
        QPainterPath QPalette QPen QPixmap QBitmap QScreen QWindow QClipboard QTransform
        QRegion QPolygon QPolygonF QTextCursor QTextDocument QTextOption QValidator
        QIntValidator QRegularExpressionValidator QMovie QImageReader QImageWriter
        QCloseEvent QKeyEvent QMouseEvent QWheelEvent QContextMenuEvent QHelpEvent
        QResizeEvent QMoveEvent QShowEvent QHideEvent QPaintEvent QEnterEvent QFocusEvent
        """,
    "QtWidgets": """
        QApplication QWidget QMainWindow QDialog QMessageBox QFileDialog QInputDialog QLabel
        QPushButton QToolButton QCheckBox QRadioButton QAbstractButton QButtonGroup
        QComboBox QLineEdit QSpinBox QDoubleSpinBox QAbstractSpinBox QPlainTextEdit
        QTextEdit QTextBrowser QListWidget QListWidgetItem QTreeWidget QTreeWidgetItem
        QScrollArea QScrollBar QAbstractScrollArea QAbstractSlider QSlider QFrame QGroupBox
        QTabWidget QStackedWidget QMenu QMenuBar QStatusBar QSystemTrayIcon QSizePolicy
        QLayout QBoxLayout QHBoxLayout QVBoxLayout QGridLayout QFormLayout QSpacerItem
        QStackedLayout QStyle QStyleOption QStyleOptionComboBox QStyleOptionFrame
        QStyleOptionButton QStylePainter QStyleFactory QToolTip QGraphicsDropShadowEffect
        QGraphicsOpacityEffect QSplitter QProgressBar QDialogButtonBox QSplashScreen
        QToolBar QWidgetAction QColorDialog QFontDialog
        """,
}
MODULES = {module: tuple(names.split()) for module, names in MODULES.items()}
MODULE_OF = {name: module for module, names in MODULES.items() for name in names}

# Names PyQt5 had that PyQt6 does not (what to use instead).
GONE = {
    "QDesktopWidget": "QGuiApplication.screens() / QScreen",
    "QRegExp": "QRegularExpression",
    "QRegExpValidator": "QRegularExpressionValidator",
    "QSound": "QtMultimedia.QSoundEffect",
    "QtWinExtras": "nothing (Qt 6 dropped it)",
}

# --------------------------------------------------------------------------
# Base classes, so an enum is found on a class that inherits it
# (QScrollArea.Shape is QFrame.Shape, QIODevice.OpenModeFlag is QIODeviceBase's).
# --------------------------------------------------------------------------

BASES = {
    "QWidget": "QObject",
    "QMainWindow": "QWidget",
    "QDialog": "QWidget",
    "QMessageBox": "QDialog",
    "QFileDialog": "QDialog",
    "QInputDialog": "QDialog",
    "QFrame": "QWidget",
    "QLabel": "QFrame",
    "QStackedWidget": "QFrame",
    "QAbstractScrollArea": "QFrame",
    "QScrollArea": "QAbstractScrollArea",
    "QPlainTextEdit": "QAbstractScrollArea",
    "QTextEdit": "QAbstractScrollArea",
    "QTextBrowser": "QTextEdit",
    "QListWidget": "QAbstractScrollArea",
    "QAbstractButton": "QWidget",
    "QPushButton": "QAbstractButton",
    "QToolButton": "QAbstractButton",
    "QCheckBox": "QAbstractButton",
    "QRadioButton": "QAbstractButton",
    "QAbstractSlider": "QWidget",
    "QScrollBar": "QAbstractSlider",
    "QSlider": "QAbstractSlider",
    "QAbstractSpinBox": "QWidget",
    "QSpinBox": "QAbstractSpinBox",
    "QComboBox": "QWidget",
    "QLineEdit": "QWidget",
    "QGroupBox": "QWidget",
    "QTabWidget": "QWidget",
    "QMenu": "QWidget",
    "QMenuBar": "QWidget",
    "QStatusBar": "QWidget",
    "QLayout": "QObject",
    "QBoxLayout": "QLayout",
    "QHBoxLayout": "QBoxLayout",
    "QVBoxLayout": "QBoxLayout",
    "QGridLayout": "QLayout",
    "QFormLayout": "QLayout",
    "QStackedLayout": "QLayout",
    "QIODevice": "QIODeviceBase",
    "QBuffer": "QIODevice",
    "QStylePainter": "QPainter",
    "QGuiApplication": "QCoreApplication",
    "QApplication": "QGuiApplication",
    "QStyleOptionComboBox": "QStyleOption",
    "QStyleOptionFrame": "QStyleOption",
    "QStyleOptionButton": "QStyleOption",
    "QSystemTrayIcon": "QObject",
    "QAction": "QObject",
    "QStyle": "QObject",
}


def lineage(name):
    """The class and its bases, nearest first."""
    seen = []
    while name and name not in seen:
        seen.append(name)
        name = BASES.get(name)
    return seen


# --------------------------------------------------------------------------
# Enums: {class: {enum: (kind, "Member Member=value ...")}}
# kind: Enum, Flag, IntEnum or IntFlag. A member without a value gets the next
# number (Enum, IntEnum) or the next free bit (Flag, IntFlag).
# --------------------------------------------------------------------------

_KEYS = " ".join(
    [f"Key_{d}={0x30 + d}" for d in range(10)]
    + [f"Key_{chr(c)}={c}" for c in range(ord("A"), ord("Z") + 1)]
    + [f"Key_F{n}={0x0100002F + n}" for n in range(1, 25)]
)

ENUMS = {
    "Qt": {
        "AlignmentFlag": (
            "Flag",
            "AlignLeft=0x1 AlignRight=0x2 AlignHCenter=0x4 AlignJustify=0x8 AlignAbsolute=0x10 "
            "AlignTop=0x20 AlignBottom=0x40 AlignVCenter=0x80 AlignBaseline=0x100 AlignCenter=0x84",
        ),
        "ApplicationState": (
            "Enum",
            "ApplicationSuspended=0 ApplicationHidden=1 ApplicationInactive=2 ApplicationActive=4",
        ),
        "AspectRatioMode": ("Enum", "IgnoreAspectRatio KeepAspectRatio KeepAspectRatioByExpanding"),
        "BrushStyle": ("Enum", "NoBrush SolidPattern"),
        "CheckState": ("Enum", "Unchecked PartiallyChecked Checked"),
        "ConnectionType": (
            "Enum",
            "AutoConnection DirectConnection QueuedConnection BlockingQueuedConnection",
        ),
        "ContextMenuPolicy": (
            "Enum",
            "NoContextMenu DefaultContextMenu ActionsContextMenu CustomContextMenu PreventContextMenu",
        ),
        "Corner": ("Enum", "TopLeftCorner TopRightCorner BottomLeftCorner BottomRightCorner"),
        "CursorShape": (
            "Enum",
            "ArrowCursor UpArrowCursor CrossCursor WaitCursor IBeamCursor SizeVerCursor SizeHorCursor "
            "SizeBDiagCursor SizeFDiagCursor SizeAllCursor BlankCursor SplitVCursor SplitHCursor "
            "PointingHandCursor ForbiddenCursor WhatsThisCursor BusyCursor OpenHandCursor "
            "ClosedHandCursor DragCopyCursor DragMoveCursor DragLinkCursor",
        ),
        "FocusPolicy": ("Enum", "NoFocus=0 TabFocus=1 ClickFocus=2 StrongFocus=11 WheelFocus=15"),
        "GlobalColor": (
            "Enum",
            "color0 color1 black white darkGray gray lightGray red green blue cyan magenta yellow "
            "darkRed darkGreen darkBlue darkCyan darkMagenta darkYellow transparent",
        ),
        "HighDpiScaleFactorRoundingPolicy": ("Enum", "Round=1 Ceil Floor RoundPreferFloor PassThrough"),
        "Key": (
            "IntEnum",
            "Key_Escape=0x01000000 Key_Tab=0x01000001 Key_Backspace=0x01000003 Key_Return=0x01000004 "
            "Key_Enter=0x01000005 Key_Insert=0x01000006 Key_Delete=0x01000007 Key_Pause=0x01000008 "
            "Key_Print=0x01000009 Key_Home=0x01000010 Key_End=0x01000011 Key_Left=0x01000012 "
            "Key_Up=0x01000013 Key_Right=0x01000014 Key_Down=0x01000015 Key_PageUp=0x01000016 "
            "Key_PageDown=0x01000017 Key_Shift=0x01000020 Key_Control=0x01000021 Key_Meta=0x01000022 "
            "Key_Alt=0x01000023 Key_Space=0x20 Key_Plus=0x2b Key_Comma=0x2c Key_Minus=0x2d "
            "Key_Period=0x2e Key_Slash=0x2f Key_Equal=0x3d Key_Underscore=0x5f " + _KEYS,
        ),
        "KeyboardModifier": (
            "Flag",
            "NoModifier=0 ShiftModifier=0x02000000 ControlModifier=0x04000000 AltModifier=0x08000000 "
            "MetaModifier=0x10000000 KeypadModifier=0x20000000 GroupSwitchModifier=0x40000000",
        ),
        "LayoutDirection": ("Enum", "LeftToRight RightToLeft LayoutDirectionAuto"),
        "MouseButton": (
            "Flag",
            "NoButton=0 LeftButton=0x1 RightButton=0x2 MiddleButton=0x4 BackButton=0x8 ForwardButton=0x10",
        ),
        "Orientation": ("Flag", "Horizontal=0x1 Vertical=0x2"),
        "PenCapStyle": ("Enum", "FlatCap=0x00 SquareCap=0x10 RoundCap=0x20"),
        "PenJoinStyle": ("Enum", "MiterJoin=0x00 BevelJoin=0x40 RoundJoin=0x80 SvgMiterJoin=0x100"),
        "PenStyle": ("Enum", "NoPen SolidLine DashLine DotLine DashDotLine DashDotDotLine CustomDashLine"),
        "ScrollBarPolicy": ("Enum", "ScrollBarAsNeeded ScrollBarAlwaysOff ScrollBarAlwaysOn"),
        "TextElideMode": ("Enum", "ElideLeft ElideRight ElideMiddle ElideNone"),
        "TextFlag": (
            "Flag",
            "TextSingleLine=0x100 TextDontClip=0x200 TextExpandTabs=0x400 TextShowMnemonic=0x800 "
            "TextWordWrap=0x1000 TextWrapAnywhere=0x2000 TextDontPrint=0x4000 TextHideMnemonic=0x8000 "
            "TextJustificationForced=0x10000",
        ),
        "TextFormat": ("Enum", "PlainText RichText AutoText MarkdownText"),
        "TextInteractionFlag": (
            "Flag",
            "NoTextInteraction=0 TextSelectableByMouse=0x1 TextSelectableByKeyboard=0x2 "
            "LinksAccessibleByMouse=0x4 LinksAccessibleByKeyboard=0x8 TextEditable=0x10",
        ),
        "TransformationMode": ("Enum", "FastTransformation SmoothTransformation"),
        "WidgetAttribute": (
            "Enum",
            "WA_Disabled WA_UnderMouse WA_MouseTracking WA_OpaquePaintEvent WA_NoSystemBackground "
            "WA_TransparentForMouseEvents WA_DeleteOnClose WA_QuitOnClose WA_ShowWithoutActivating "
            "WA_StyledBackground WA_TranslucentBackground WA_Hover WA_NativeWindow "
            "WA_DontShowOnScreen WA_AlwaysShowToolTips WA_SetFont WA_LayoutUsesWidgetRect",
        ),
        "WindowModality": ("Enum", "NonModal WindowModal ApplicationModal"),
        "WindowState": (
            "Flag",
            "WindowNoState=0 WindowMinimized=0x1 WindowMaximized=0x2 WindowFullScreen=0x4 WindowActive=0x8",
        ),
        "WindowType": (
            "Flag",
            "Widget=0 Window=0x1 Dialog=0x3 Sheet=0x5 Drawer=0x7 Popup=0x9 Tool=0xb ToolTip=0xd "
            "SplashScreen=0xf Desktop=0x11 SubWindow=0x12 ForeignWindow=0x21 CoverWindow=0x41 "
            "MSWindowsFixedSizeDialogHint=0x100 MSWindowsOwnDC=0x200 BypassWindowManagerHint=0x400 "
            "FramelessWindowHint=0x800 WindowTitleHint=0x1000 WindowSystemMenuHint=0x2000 "
            "WindowMinimizeButtonHint=0x4000 WindowMaximizeButtonHint=0x8000 "
            "WindowMinMaxButtonsHint=0xc000 WindowContextHelpButtonHint=0x10000 "
            "WindowShadeButtonHint=0x20000 WindowStaysOnTopHint=0x40000 "
            "WindowTransparentForInput=0x80000 WindowOverridesSystemGestures=0x100000 "
            "WindowDoesNotAcceptFocus=0x200000 CustomizeWindowHint=0x02000000 "
            "WindowStaysOnBottomHint=0x04000000 WindowCloseButtonHint=0x08000000 "
            "NoDropShadowWindowHint=0x40000000",
        ),
    },
    "QEvent": {
        "Type": (
            "IntEnum",
            "None_=0 Timer=1 MouseButtonPress=2 MouseButtonRelease=3 MouseButtonDblClick=4 MouseMove=5 "
            "KeyPress=6 KeyRelease=7 FocusIn=8 FocusOut=9 Enter=10 Leave=11 Paint=12 Move=13 Resize=14 "
            "Show=17 Hide=18 Close=19 ParentChange=21 WindowActivate=24 WindowDeactivate=25 Wheel=31 "
            "WindowTitleChange=33 ApplicationFontChange=36 ApplicationPaletteChange=38 "
            "PaletteChange=39 Clipboard=40 ShortcutOverride=51 DeferredDelete=52 ChildAdded=68 "
            "ChildPolished=69 ChildRemoved=71 Polish=75 LayoutRequest=76 UpdateRequest=77 "
            "ContextMenu=82 LanguageChange=89 FontChange=97 EnabledChange=98 ActivationChange=99 "
            "StyleChange=100 WindowStateChange=105 ToolTip=110 StatusTip=112 HoverEnter=127 "
            "HoverLeave=128 HoverMove=129 WinIdChange=203 ApplicationStateChange=214 "
            "DevicePixelRatioChange=222 User=1000 MaxUser=65535",
        ),
    },
    "QFrame": {
        "Shape": ("Enum", "NoFrame=0 Box=1 Panel=2 WinPanel=3 HLine=4 VLine=5 StyledPanel=6"),
        "Shadow": ("Enum", "Plain=0x10 Raised=0x20 Sunken=0x30"),
    },
    "QIODeviceBase": {
        "OpenModeFlag": (
            "Flag",
            "NotOpen=0 ReadOnly=0x1 WriteOnly=0x2 ReadWrite=0x3 Append=0x4 Truncate=0x8 Text=0x10 "
            "Unbuffered=0x20 NewOnly=0x40 ExistingOnly=0x80",
        ),
    },
    "QKeySequence": {
        "StandardKey": (
            "Enum",
            "UnknownKey HelpContents WhatsThis Open Close Save New Delete Cut Copy Paste Undo Redo Back "
            "Forward Refresh ZoomIn ZoomOut Print AddTab NextChild PreviousChild Find FindNext "
            "FindPrevious Replace SelectAll Bold Italic Underline Quit Preferences FullScreen "
            "Deselect Backspace Cancel",
        ),
        "SequenceFormat": ("Enum", "NativeText PortableText"),
    },
    "QLayout": {
        "SizeConstraint": (
            "Enum",
            "SetDefaultConstraint SetNoConstraint SetMinimumSize SetFixedSize SetMaximumSize SetMinAndMaxSize",
        ),
    },
    "QDialog": {
        "DialogCode": ("IntEnum", "Rejected=0 Accepted=1"),
    },
    "QMessageBox": {
        "ButtonRole": (
            "Enum",
            "InvalidRole=-1 AcceptRole=0 RejectRole DestructiveRole ActionRole HelpRole YesRole "
            "NoRole ResetRole ApplyRole",
        ),
        "Icon": ("Enum", "NoIcon=0 Information=1 Warning=2 Critical=3 Question=4"),
        "StandardButton": (
            "IntFlag",
            "NoButton=0 Ok=0x400 Save=0x800 SaveAll=0x1000 Open=0x2000 Yes=0x4000 YesToAll=0x8000 "
            "No=0x10000 NoToAll=0x20000 Abort=0x40000 Retry=0x80000 Ignore=0x100000 Close=0x200000 "
            "Cancel=0x400000 Discard=0x800000 Help=0x1000000 Apply=0x2000000 Reset=0x4000000 "
            "RestoreDefaults=0x8000000",
        ),
    },
    "QPainter": {
        "RenderHint": (
            "Flag",
            "Antialiasing=0x1 TextAntialiasing=0x2 SmoothPixmapTransform=0x4 "
            "VerticalSubpixelPositioning=0x8 LosslessImageRendering=0x40 NonCosmeticBrushPatterns=0x80",
        ),
    },
    "QPalette": {
        "ColorGroup": ("Enum", "Active=0 Disabled=1 Inactive=2 NColorGroups=3 Current=4 All=5 Normal=0"),
        "ColorRole": (
            "Enum",
            "WindowText=0 Button Light Midlight Dark Mid Text BrightText ButtonText Base Window Shadow "
            "Highlight HighlightedText Link LinkVisited AlternateBase NoRole ToolTipBase ToolTipText "
            "PlaceholderText",
        ),
    },
    "QPlainTextEdit": {
        "LineWrapMode": ("Enum", "NoWrap WidgetWidth"),
    },
    "QSizePolicy": {
        "Policy": (
            "Enum",
            "Fixed=0 Minimum=1 MinimumExpanding=3 Maximum=4 Preferred=5 Expanding=7 Ignored=13",
        ),
    },
    "QStyle": {
        "ComplexControl": (
            "Enum",
            "CC_SpinBox CC_ComboBox CC_ScrollBar CC_Slider CC_ToolButton CC_TitleBar CC_Dial "
            "CC_GroupBox CC_MdiControls",
        ),
        "SubControl": (
            "Flag",
            "SC_None=0 SC_ComboBoxFrame=0x1 SC_ComboBoxEditField=0x2 SC_ComboBoxArrow=0x4 "
            "SC_ComboBoxListBoxPopup=0x8",
        ),
        "PrimitiveElement": (
            "Enum",
            "PE_Frame PE_FrameDefaultButton PE_FrameDockWidget PE_FrameFocusRect PE_FrameGroupBox "
            "PE_FrameLineEdit PE_FrameMenu PE_FrameStatusBarItem PE_FrameTabWidget PE_FrameWindow "
            "PE_FrameButtonBevel PE_FrameButtonTool PE_FrameTabBarBase PE_PanelButtonCommand "
            "PE_PanelButtonBevel PE_PanelButtonTool PE_PanelMenuBar PE_PanelToolBar PE_PanelLineEdit "
            "PE_IndicatorArrowDown PE_IndicatorArrowLeft PE_IndicatorArrowRight PE_IndicatorArrowUp",
        ),
        "SubElement": (
            "Enum",
            "SE_PushButtonContents SE_PushButtonFocusRect SE_CheckBoxIndicator SE_CheckBoxContents "
            "SE_ComboBoxFocusRect SE_LineEditContents SE_FrameContents",
        ),
        "PixelMetric": (
            "Enum",
            "PM_ButtonMargin PM_ButtonDefaultIndicator PM_MenuButtonIndicator PM_DefaultFrameWidth "
            "PM_SpinBoxFrameWidth PM_ComboBoxFrameWidth PM_ScrollBarExtent PM_ScrollBarSliderMin "
            "PM_TitleBarHeight PM_SmallIconSize PM_LargeIconSize PM_LayoutLeftMargin "
            "PM_LayoutTopMargin PM_LayoutRightMargin PM_LayoutBottomMargin PM_LayoutHorizontalSpacing "
            "PM_LayoutVerticalSpacing PM_ToolTipLabelFrameWidth PM_IndicatorWidth PM_IndicatorHeight",
        ),
    },
    "QSystemTrayIcon": {
        "ActivationReason": ("Enum", "Unknown Context DoubleClick Trigger MiddleClick"),
        "MessageIcon": ("Enum", "NoIcon Information Warning Critical"),
    },
}

KINDS = ("Enum", "Flag", "IntEnum", "IntFlag")
FLAG_KINDS = ("Flag", "IntFlag")


def members(owner, enum):
    """[(member, value)] of owner.enum, values filled in as Qt would number them."""
    kind, text = ENUMS[owner][enum]
    result, used, last = [], set(), -1
    for word in text.split():
        name, _, given = word.partition("=")
        if given:
            value = int(given, 0)
        elif kind in FLAG_KINDS:
            value = 1
            while value in used:
                value <<= 1
        else:
            value = last + 1
        result.append((name, value))
        used.add(value)
        last = value
    return result


def enum_of(owner, name):
    """(class that defines it, enum) when owner.name is a PyQt6 enum, or None."""
    for cls in lineage(owner):
        if name in ENUMS.get(cls, {}):
            return cls, name
    return None


def scoped(owner, member):
    """The PyQt6 enum that holds owner.member (a PyQt5 short name), e.g. ("QFrame", "Shape")."""
    found = []
    for cls in lineage(owner):
        for enum in ENUMS.get(cls, {}):
            if any(name == member for name, _ in members(cls, enum)):
                found.append((cls, enum))
        if found:
            break
    return found[0] if len(found) == 1 else None
