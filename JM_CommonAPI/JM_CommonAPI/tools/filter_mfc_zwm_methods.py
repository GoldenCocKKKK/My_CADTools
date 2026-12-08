#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Remove obvious MFC / ZWCAD(Zc) SDK methods from API_Count_Merged.json."""

import json
import re
from pathlib import Path

JSON_PATH = Path(r"c:\Users\zwsoft\Desktop\API_Count_Merged.json")

MFC_CLASSES = {
    "CString", "CStringA", "CStringW", "CStringArray",
    "CWnd", "CDialog", "CDialogEx", "CFrameWnd", "CView", "CWinApp", "CWinThread",
    "CDocument", "CComboBox", "CEdit", "CButton", "CStatic", "CListBox",
    "CScrollBar", "CTabCtrl", "CToolTipCtrl", "CSpinButtonCtrl", "CRichEditCtrl",
    "CTreeCtrl", "CListCtrl", "CProgressCtrl", "CSliderCtrl",
    "CDC", "CPaintDC", "CClientDC", "CWindowDC", "CMemDC",
    "CBitmap", "CBrush", "CPen", "CFont", "CPalette", "CRgn", "CImageList",
    "CPoint", "CSize", "CRect", "CRectTracker",
    "CMenu", "CFile", "CArchive", "CStdioFile", "CFileDialog",
    "CPropertySheet", "CPropertyPage", "CToolBar", "CStatusBar", "CReBar",
    "CAcUiDialog", "CAcModuleResourceOverride", "CMapStringToString",
    "CSwitchAppRes", "CDocData", "CHoverButton", "CSlbBtn", "CPositiveEdit",
    "CButtonST", "CBitmapButton", "CSlb", "CTempOrthomodeOverride", "CSysVar",
    "CBrepHideUtility", "COleVariant", "COleDataSource",
}

ZW_SDK_CLASS_PREFIXES = ("Zc", "Ac")
ZW_SDK_NAMESPACES = {"Zcad", "Acad"}

BARE_SDK_METHODS = {
    # MFC / Win32 UI
    "ShowWindow", "DestroyWindow", "GetSafeHwnd", "GetWindowRect", "MoveWindow",
    "EnableWindow", "SetWindowText", "GetWindowText", "SetFont", "Invalidate",
    "UpdateWindow", "SetFocus", "GetDlgItem", "DoModal", "EndDialog",
    "SetWindowPos", "GetClientRect", "ScreenToClient", "ClientToScreen",
    "SetCapture", "ReleaseCapture", "SetCursor", "LoadCursor",
    "GetDC", "ReleaseDC", "RedrawWindow", "BringWindowToTop",
    # ZWCAD / ObjectARX entity & editor API (unresolved bare calls)
    "close", "erase", "intersectWith", "getLayer", "getLayerId", "objectId",
    "transformBy", "pickPoint", "setAngles", "addAllowedClass", "getZwcadmOptionData",
    "setAllowNone", "go", "value", "isOn", "angleTo", "normalize", "crossProduct",
    "isParallelTo", "distanceTo", "getGeomExtents", "append", "setDatabaseDefaults",
    "open", "upgradeOpen", "downgradeOpen", "highlight", "unhighlight",
    "getStartPoint", "getEndPoint", "setStartPoint", "setEndPoint",
    "getPointAt", "setPointAt", "getDistAtPoint", "getClosestPointTo",
    "explode", "clone", "copyFrom", "getAcDbHandle", "setLayer",
    "setColorIndex", "setLinetype", "setLinetypeScale", "setLineWeight",
    "getGripPoints", "moveGripPointsAt", "getStretchPoints", "moveStretchPointsAt",
    "getOsnapPoints", "getSubentPathsAtGsMarker", "getSubentPathGeomExtents",
    "getGsMarkersAtSubentPath", "getSubentClassId", "transformSubentPathsBy",
    "getSubentPathGeomExtents", "subentPtr", "applyPartialUndo",
}


def base_name(entry: str) -> str:
    return re.sub(r" x\d+$", "", entry.strip())


def is_mfc_or_zw_class(class_name: str) -> bool:
    if "zwm" in class_name.lower():
        return True
    if class_name in MFC_CLASSES:
        return True
    root = class_name.split("::", 1)[0]
    if root in ZW_SDK_NAMESPACES:
        return True
    if class_name.startswith(ZW_SDK_CLASS_PREFIXES):
        return True
    return False


def should_remove_method(entry: str) -> bool:
    name = base_name(entry)
    if "::" in name:
        cls, _method = name.split("::", 1)
        return is_mfc_or_zw_class(cls)
    return name in BARE_SDK_METHODS


def main() -> None:
    data = json.loads(JSON_PATH.read_text(encoding="utf-8-sig"))
    before = len(data["methods"])
    data["methods"] = [m for m in data["methods"] if not should_remove_method(m)]
    removed = before - len(data["methods"])

    JSON_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=4) + "\n", encoding="utf-8")
    print(f"methods: {before} -> {len(data['methods'])} (removed {removed})")


if __name__ == "__main__":
    main()
