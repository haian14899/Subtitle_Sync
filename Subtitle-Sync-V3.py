#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Subtitle Sync v3 - Biểu đồ độ lệch
pip install PySide6 numpy
python subtitle_sync_v3.py
pyinstaller --onefile --windowed --name SubtitleSync subtitle_sync_v3.py
"""
import re, sys
from dataclasses import dataclass, field
from pathlib import Path
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import *
from PySide6.QtGui import QColor, QPainter, QPen, QBrush
from PySide6.QtCore import QPointF, QRectF

@dataclass
class Sub:
    start: float; end: float; text: str

@dataclass
class Anchor:
    vi_idx: int; en_idx: int
    vi_time: float; en_time: float
    token: str = "thủ công"
    enabled: bool = True
    manual: bool = False

TIME_RE = re.compile(r'(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)')

def parse_srt(path):
    raw = Path(path).read_bytes()
    for enc in ('utf-8-sig','utf-8','cp1258','windows-1252'):
        try: text = raw.decode(enc); break
        except UnicodeDecodeError: continue
    else: text = raw.decode('utf-8', errors='ignore')
    subs=[]
    for block in re.split(r'\n\s*\n', text.replace('\r\n','\n')):
        m=TIME_RE.search(block)
        if not m: continue
        g=list(map(int,m.groups()))
        txt='\n'.join(l.strip() for l in block[m.end():].strip().splitlines() if l.strip())
        if txt: subs.append(Sub(g[0]*3600+g[1]*60+g[2]+g[3]/1000,
                                g[4]*3600+g[5]*60+g[6]+g[7]/1000, txt))
    return sorted(subs, key=lambda s:s.start)

def fmt(t):
    total_ms=int(round(max(0.0,t)*1000))
    h,rem=divmod(total_ms,3600000); m,rem=divmod(rem,60000); s,ms=divmod(rem,1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

def write_srt(subs,path):
    Path(path).write_text('\n'.join(
        f"{i}\n{fmt(s.start)} --> {fmt(max(s.end,s.start+0.4))}\n{s.text}\n"
        for i,s in enumerate(subs,1)), encoding='utf-8-sig')


TIME_FMT_RE=re.compile(r'^\d{2}:\d{2}:\d{2},\d{3}$')
def validate_subs(subs):
    issues=[]
    for i,s in enumerate(subs):
        n=i+1
        if not TIME_FMT_RE.match(fmt(s.start)) or not TIME_FMT_RE.match(fmt(s.end)):
            issues.append(('lỗi',n,f"Sai định dạng giờ: {fmt(s.start)} --> {fmt(s.end)}"))
        if s.start<0: issues.append(('lỗi',n,"Giờ bắt đầu âm"))
        if s.end<=s.start: issues.append(('lỗi',n,"Kết thúc không sau bắt đầu"))
        if not s.text.strip(): issues.append(('lỗi',n,"Dòng trống"))
        dur=s.end-s.start
        if 0<dur<0.4: issues.append(('cảnh báo',n,f"Hiện quá ngắn {dur:.2f}s"))
        if dur>7: issues.append(('cảnh báo',n,f"Hiện quá lâu {dur:.1f}s"))
        chars=len(re.sub(r'<[^>]+>','',s.text).replace('\n',' '))
        if dur>0 and chars/dur>25: issues.append(('cảnh báo',n,f"Đọc quá nhanh {chars/dur:.0f} ký tự/giây"))
        if i+1<len(subs):
            nxt=subs[i+1]
            if nxt.start<s.start: issues.append(('lỗi',n,"Sai thứ tự thời gian"))
            elif nxt.start<s.end: issues.append(('lỗi',n,f"Chồng lấn dòng {n+1} {s.end-nxt.start:.2f}s"))
    return issues

def auto_fix(subs):
    fixed=[Sub(max(0.0,s.start),max(0.0,s.end),s.text) for s in subs if s.text.strip()]
    fixed.sort(key=lambda s:s.start)
    for i,s in enumerate(fixed):
        if s.end<=s.start+0.4: s.end=s.start+0.8
        if i+1<len(fixed) and s.end>fixed[i+1].start:
            trimmed=fixed[i+1].start-0.04
            if trimmed>s.start+0.4: s.end=trimmed
            else:
                shift=s.end+0.04-fixed[i+1].start
                fixed[i+1].start+=shift; fixed[i+1].end+=shift
    return fixed

def tokens(text):
    clean=re.sub(r'<[^>]+>','',text)
    return set(re.findall(r'\d[\d.,:]*\d|\d',clean)) | \
           set(w.lower() for w in re.findall(r'\b[A-Z][a-z]{2,}\b',clean))

def suggest_anchors(en,vi):
    """Gợi ý neo, KHÔNG tự chốt: trả về kèm token để user kiểm chứng."""
    index={}
    for i,s in enumerate(en):
        for tok in tokens(s.text): index.setdefault(tok,[]).append(i)
    cands=[]
    for vi_idx,s in enumerate(vi):
        for tok in tokens(s.text):
            hits=index.get(tok,[])
            if len(hits)==1:
                cands.append(Anchor(vi_idx,hits[0],s.start,en[hits[0]].start,tok))
    if len(cands)<2: return cands
    # RANSAC chỉ để ĐÁNH DẤU gợi ý đáng tin (enabled), neo lạ vẫn hiện nhưng tắt sẵn
    pts=np.array([(c.vi_time,c.en_time) for c in cands]); best=np.array([])
    rng=np.random.default_rng(0)
    for _ in range(300):
        i,j=rng.choice(len(pts),2,replace=False)
        if abs(pts[i,0]-pts[j,0])<60: continue
        a=(pts[j,1]-pts[i,1])/(pts[j,0]-pts[i,0])
        if not 0.85<a<1.15: continue
        b=pts[i,1]-a*pts[i,0]
        inl=np.where(np.abs(pts[:,1]-(a*pts[:,0]+b))<1.5)[0]
        if len(inl)>len(best): best=inl
    good=set(best.tolist()) if len(best)>=2 else set(range(len(cands)))
    for i,c in enumerate(cands): c.enabled = i in good
    # Khử trùng: 1 dòng Việt chỉ giữ 1 neo, ưu tiên neo đang bật
    seen={}
    for c in sorted(cands,key=lambda x:(x.vi_time,not x.enabled)):
        seen.setdefault(c.vi_idx,c)
    return sorted(seen.values(),key=lambda x:x.vi_time)

def align(vi,anchors,mode):
    pts=sorted([(a.vi_time,a.en_time) for a in anchors if a.enabled])
    if not pts: return [Sub(s.start,s.end,s.text) for s in vi],"Chưa có neo nào được bật"
    if mode=='fixed' or len(pts)==1:
        off=float(np.median([e-v for v,e in pts]))
        return [Sub(s.start+off,s.end+off,s.text) for s in vi],f"Lệch cố định {off:+.3f}s | {len(pts)} neo"
    arr=np.array(pts)
    if mode=='linear':
        a,b=np.polyfit(arr[:,0],arr[:,1],1)
        return [Sub(a*s.start+b,a*s.end+b,s.text) for s in vi],f"Trôi FPS t'={a:.6f}*t{b:+.3f} | {len(pts)} neo"
    # piecewise: gộp neo cách nhau <20s (neo thủ công luôn giữ)
    xs,ys=arr[:,0],arr[:,1]
    def map_t(t):
        if t<xs[0]: return t+(ys[0]-xs[0])
        if t>xs[-1]: return t+(ys[-1]-xs[-1])
        return float(np.interp(t,xs,ys))
    return [Sub(map_t(s.start),map_t(s.end),s.text) for s in vi],f"Từng đoạn | {len(pts)} neo đang bật"

class DropZone(QLabel):
    def __init__(self,title,cb):
        super().__init__(f"{title}\nKéo thả .srt vào đây hoặc bấm để chọn")
        self.cb=cb; self.setAlignment(Qt.AlignCenter); self.setAcceptDrops(True)
        self.setMinimumHeight(70)
        self.setStyleSheet("border:2px dashed #888;border-radius:10px;padding:10px;")
    def dragEnterEvent(self,e):
        if e.mimeData().hasUrls(): e.acceptProposedAction()
    def dropEvent(self,e):
        p=[u.toLocalFile() for u in e.mimeData().urls() if u.toLocalFile().lower().endswith('.srt')]
        if p: self.cb(p[0])
    def mousePressEvent(self,e):
        p,_=QFileDialog.getOpenFileName(self,"Chọn phụ đề","","Subtitle (*.srt)")
        if p: self.cb(p)
    def set_file(self,path,n):
        self.setText(f"{Path(path).name}\n{n} dòng")
        self.setStyleSheet("border:2px solid #2e7d32;border-radius:10px;padding:10px;background:#e8f5e9;")

def make_table(headers):
    t=QTableWidget(0,len(headers)); t.setHorizontalHeaderLabels(headers)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.horizontalHeader().setSectionResizeMode(len(headers)-1,QHeaderView.Stretch)
    return t


class DeviationChart(QWidget):
    """Biểu đồ độ lệch (giờ Anh - giờ Việt) theo thời gian phim.
    Điểm nằm xa đường cong chung = neo nghi ngờ. Click điểm để chọn neo."""
    def __init__(self, on_pick):
        super().__init__()
        self.on_pick = on_pick
        self.anchors = []; self.duration = 1.0; self.selected = -1
        self.setMinimumHeight(190); self.setMouseTracking(True)
        self.setToolTip("Trục ngang: thời gian phim | Trục dọc: độ lệch (giây)\n"
                        "● xanh: neo đang dùng  ○ xám: neo đang tắt  ◆ cam: neo thủ công\n"
                        "Click vào điểm để nhảy tới neo đó")
    def set_data(self, anchors, duration, selected=-1):
        self.anchors = anchors; self.duration = max(duration, 1.0); self.selected = selected
        self.update()
    def _plot_rect(self):
        return QRectF(58, 14, max(self.width()-76, 10), max(self.height()-48, 10))
    def _scales(self):
        offs = [a.en_time-a.vi_time for a in self.anchors] or [0.0]
        lo, hi = min(min(offs), 0.0), max(max(offs), 0.0)
        pad = max((hi-lo)*0.15, 0.5)
        return lo-pad, hi+pad
    def _to_xy(self, t, off):
        r = self._plot_rect(); lo, hi = self._scales()
        x = r.left() + r.width() * t / self.duration
        y = r.bottom() - r.height() * (off-lo) / (hi-lo)
        return QPointF(x, y)
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = self._plot_rect(); lo, hi = self._scales()
        p.fillRect(self.rect(), QColor("#fafafa"))
        # lưới ngang + nhãn độ lệch
        for i in range(5):
            off = lo + (hi-lo)*i/4; y = self._to_xy(0, off).y()
            p.setPen(QPen(QColor("#e0e0e0"), 1)); p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
            p.setPen(QColor("#555555")); p.drawText(QRectF(0, y-8, 52, 16), Qt.AlignRight, f"{off:+.1f}s")
        # đường 0 giây
        y0 = self._to_xy(0, 0).y()
        p.setPen(QPen(QColor("#bdbdbd"), 1, Qt.DashLine)); p.drawLine(QPointF(r.left(), y0), QPointF(r.right(), y0))
        # nhãn thời gian phim
        p.setPen(QColor("#555555"))
        for i in range(7):
            t = self.duration*i/6; x = self._to_xy(t, 0).x()
            p.drawText(QRectF(x-30, r.bottom()+4, 60, 16), Qt.AlignCenter, fmt(t)[:8])
        p.drawText(QRectF(r.left(), 0, 320, 14), Qt.AlignLeft, "Độ lệch theo thời gian phim")
        if not self.anchors:
            p.setPen(QColor("#999999"))
            p.drawText(r, Qt.AlignCenter, "Chưa có neo - nạp 2 file để xem biểu đồ")
            return
        # đường cong lệch suy ra từ các neo đang bật
        on = sorted([a for a in self.anchors if a.enabled], key=lambda a: a.vi_time)
        if len(on) >= 2:
            p.setPen(QPen(QColor("#1565c0"), 2))
            pts = [self._to_xy(0, on[0].en_time-on[0].vi_time)]
            pts += [self._to_xy(a.vi_time, a.en_time-a.vi_time) for a in on]
            pts.append(self._to_xy(self.duration, on[-1].en_time-on[-1].vi_time))
            for a_, b_ in zip(pts, pts[1:]): p.drawLine(a_, b_)
        # các điểm neo
        for i, a in enumerate(self.anchors):
            pt = self._to_xy(a.vi_time, a.en_time-a.vi_time)
            if i == self.selected:
                p.setPen(QPen(QColor("#d32f2f"), 2)); p.setBrush(Qt.NoBrush)
                p.drawEllipse(pt, 10, 10)
            if a.manual:
                p.setPen(QPen(QColor("#e65100"), 1.5)); p.setBrush(QBrush(QColor("#ff9800")))
                p.drawPolygon([QPointF(pt.x(), pt.y()-7), QPointF(pt.x()+7, pt.y()),
                               QPointF(pt.x(), pt.y()+7), QPointF(pt.x()-7, pt.y())])
            elif a.enabled:
                p.setPen(QPen(QColor("#2e7d32"), 1.5)); p.setBrush(QBrush(QColor("#66bb6a")))
                p.drawEllipse(pt, 5, 5)
            else:
                p.setPen(QPen(QColor("#9e9e9e"), 1.5)); p.setBrush(Qt.NoBrush)
                p.drawEllipse(pt, 5, 5)
    def mousePressEvent(self, e):
        best, best_d = -1, 18.0  # bán kính bắt điểm 18px
        for i, a in enumerate(self.anchors):
            pt = self._to_xy(a.vi_time, a.en_time-a.vi_time)
            d = ((pt.x()-e.position().x())**2 + (pt.y()-e.position().y())**2) ** 0.5
            if d < best_d: best, best_d = i, d
        if best >= 0: self.on_pick(best)
    def mouseMoveEvent(self, e):
        for a in self.anchors:
            pt = self._to_xy(a.vi_time, a.en_time-a.vi_time)
            if abs(pt.x()-e.position().x()) < 9 and abs(pt.y()-e.position().y()) < 9:
                self.setToolTip(f"Neo '{a.token}' tại {fmt(a.vi_time)}\n"
                                f"Lệch {a.en_time-a.vi_time:+.2f}s | {'đang dùng' if a.enabled else 'đang tắt'}"
                                f"{' | thủ công' if a.manual else ''}\nClick để chọn neo này")
                return

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Subtitle Sync v3 - Biểu đồ độ lệch theo thời gian")
        self.resize(1280,760)
        self.en=self.vi=self.result=[]; self.anchors=[]; self.vi_path=""
        root=QWidget(); self.setCentralWidget(root); layout=QVBoxLayout(root)

        zones=QHBoxLayout()
        self.zone_en=DropZone("🇬🇧 ANH (chuẩn giờ)",self.load_en)
        self.zone_vi=DropZone("🇻🇳 VIỆT (bị lệch)",self.load_vi)
        zones.addWidget(self.zone_en); zones.addWidget(self.zone_vi); layout.addLayout(zones)

        bar=QHBoxLayout()
        self.mode=QComboBox()
        self.mode.addItem("Từng đoạn (theo neo đã chọn)","piecewise")
        self.mode.addItem("Trôi FPS","linear"); self.mode.addItem("Lệch cố định","fixed")
        self.mode.currentIndexChanged.connect(self.recalc)
        btn_suggest=QPushButton("🔍 Tìm neo gợi ý"); btn_suggest.clicked.connect(self.do_suggest)
        btn_add=QPushButton("➕ Thêm neo từ 2 dòng đang chọn"); btn_add.clicked.connect(self.add_manual)
        btn_del=QPushButton("🗑 Xoá neo đang chọn"); btn_del.clicked.connect(self.del_anchor)
        btn_save=QPushButton("💾 Xuất .srt"); btn_save.clicked.connect(self.save)
        for w in (QLabel("Chế độ:"),self.mode,btn_suggest,btn_add,btn_del,btn_save): bar.addWidget(w)
        layout.addLayout(bar)

        self.status=QLabel("Nạp 2 file → Tìm neo gợi ý → tick/bỏ neo sai → hoặc click 1 dòng Anh + 1 dòng Việt rồi Thêm neo.")
        layout.addWidget(self.status)
        self.chart=DeviationChart(self.pick_anchor_from_chart)
        layout.addWidget(self.chart)

        split=QSplitter(Qt.Horizontal)
        self.tbl_en=make_table(["#","Giờ Anh","Nội dung Anh"])
        self.tbl_vi=make_table(["#","Giờ Việt gốc","Giờ sau khớp","Nội dung Việt"])
        # Bảng neo: cột đầu là checkbox
        self.tbl_anchor=make_table(["Dùng","Neo (token)","Giờ Việt → Giờ Anh","Lệch","Việt  ↔  Anh"])
        for title,tbl in (("PHỤ ĐỀ ANH",self.tbl_en),("PHỤ ĐỀ VIỆT",self.tbl_vi),("ĐIỂM NEO GỢI Ý / THỦ CÔNG",self.tbl_anchor)):
            box=QWidget(); v=QVBoxLayout(box); v.addWidget(QLabel(f"<b>{title}</b>")); v.addWidget(tbl)
            split.addWidget(box)
        split.setSizes([380,420,480]); layout.addWidget(split,1)
        self.tbl_anchor.itemChanged.connect(self.anchor_toggled)
        self.tbl_anchor.itemSelectionChanged.connect(self.jump_to_anchor)

    # ----- nạp file -----
    def load_en(self,p): self.en=parse_srt(p); self.zone_en.set_file(p,len(self.en)); self.fill_subs(); self.maybe_suggest()
    def load_vi(self,p): self.vi=parse_srt(p); self.vi_path=p; self.zone_vi.set_file(p,len(self.vi)); self.fill_subs(); self.maybe_suggest()
    def maybe_suggest(self):
        if self.en and self.vi: self.do_suggest()
    def fill_subs(self):
        self.tbl_en.setRowCount(len(self.en))
        for i,s in enumerate(self.en):
            for c,v in enumerate([i+1,fmt(s.start),s.text.replace('\n',' ')]):
                self.tbl_en.setItem(i,c,QTableWidgetItem(str(v)))
        self.tbl_vi.setRowCount(len(self.vi))
        for i,s in enumerate(self.vi):
            for c,v in enumerate([i+1,fmt(s.start),"",s.text.replace('\n',' ')]):
                self.tbl_vi.setItem(i,c,QTableWidgetItem(str(v)))

    # ----- neo -----
    def do_suggest(self):
        if not self.en or not self.vi: return
        manual=[a for a in self.anchors if a.manual]
        self.anchors=sorted(suggest_anchors(self.en,self.vi)+manual,key=lambda a:a.vi_time)
        self.fill_anchors(); self.recalc()
    def fill_anchors(self):
        self.tbl_anchor.blockSignals(True)
        self.tbl_anchor.setRowCount(len(self.anchors))
        for i,a in enumerate(self.anchors):
            chk=QTableWidgetItem(); chk.setFlags(Qt.ItemIsUserCheckable|Qt.ItemIsEnabled|Qt.ItemIsSelectable)
            chk.setCheckState(Qt.Checked if a.enabled else Qt.Unchecked)
            self.tbl_anchor.setItem(i,0,chk)
            vals=[("✋ " if a.manual else "")+a.token,
                  f"{fmt(a.vi_time)} → {fmt(a.en_time)}",
                  f"{a.en_time-a.vi_time:+.2f}s",
                  f"{self.vi[a.vi_idx].text.replace(chr(10),' ')}  ↔  {self.en[a.en_idx].text.replace(chr(10),' ')}"]
            for c,v in enumerate(vals,1):
                item=QTableWidgetItem(v)
                if not a.enabled: item.setForeground(QColor("#999999"))
                if a.manual: item.setBackground(QColor("#fff3e0"))
                self.tbl_anchor.setItem(i,c,item)
        self.tbl_anchor.blockSignals(False)
    def anchor_toggled(self,item):
        if item.column()!=0: return
        self.anchors[item.row()].enabled = item.checkState()==Qt.Checked
        self.fill_anchors(); self.recalc()
    def jump_to_anchor(self):
        rows=self.tbl_anchor.selectionModel().selectedRows()
        if not rows: return
        a=self.anchors[rows[0].row()]
        for tbl,idx in ((self.tbl_en,a.en_idx),(self.tbl_vi,a.vi_idx)):
            tbl.selectRow(idx); tbl.scrollToItem(tbl.item(idx,0),QAbstractItemView.PositionAtCenter)
        self.chart.selected=rows[0].row(); self.chart.update()
    def pick_anchor_from_chart(self,idx):
        self.tbl_anchor.selectRow(idx)
        self.tbl_anchor.scrollToItem(self.tbl_anchor.item(idx,0),QAbstractItemView.PositionAtCenter)
        self.jump_to_anchor()
    def add_manual(self):
        en_rows=self.tbl_en.selectionModel().selectedRows()
        vi_rows=self.tbl_vi.selectionModel().selectedRows()
        if not en_rows or not vi_rows:
            QMessageBox.information(self,"Chưa chọn dòng","Click 1 dòng ở bảng Anh và 1 dòng tương ứng ở bảng Việt trước."); return
        ei,vi_ = en_rows[0].row(),vi_rows[0].row()
        self.anchors=[a for a in self.anchors if a.vi_idx!=vi_]
        self.anchors.append(Anchor(vi_,ei,self.vi[vi_].start,self.en[ei].start,"thủ công",True,True))
        self.anchors.sort(key=lambda a:a.vi_time)
        self.fill_anchors(); self.recalc()
    def del_anchor(self):
        rows=self.tbl_anchor.selectionModel().selectedRows()
        if rows:
            del self.anchors[rows[0].row()]; self.fill_anchors(); self.recalc()

    # ----- tính lại & xuất -----
    def recalc(self):
        if not self.vi: return
        self.result,msg=align(self.vi,self.anchors,self.mode.currentData())
        on=sum(a.enabled for a in self.anchors)
        self.status.setText(f"{msg} | Neo gợi ý: {len(self.anchors)} (đang dùng {on}, tắt {len(self.anchors)-on})")
        for i,s in enumerate(self.result):
            self.tbl_vi.setItem(i,2,QTableWidgetItem(fmt(s.start)))
        dur=max([s.end for s in self.vi]+[s.end for s in self.en]+[1])
        rows=self.tbl_anchor.selectionModel().selectedRows()
        self.chart.set_data(self.anchors,dur,rows[0].row() if rows else -1)
    def save(self):
        if not self.result: return
        subs=self.result; issues=validate_subs(subs)
        if issues:
            errors=[x for x in issues if x[0]=='lỗi']; warns=[x for x in issues if x[0]=='cảnh báo']
            box=QMessageBox(self); box.setWindowTitle("Kiểm tra trước khi xuất")
            box.setIcon(QMessageBox.Warning if errors else QMessageBox.Information)
            box.setText(f"Phát hiện {len(errors)} lỗi, {len(warns)} cảnh báo.")
            box.setDetailedText('\n'.join(f"[{m}] Dòng {n}: {d}" for m,n,d in issues[:30]))
            btn_fix=box.addButton("Tự sửa rồi xuất",QMessageBox.AcceptRole)
            btn_anyway=box.addButton("Vẫn xuất nguyên trạng",QMessageBox.DestructiveRole)
            box.addButton("Huỷ",QMessageBox.RejectRole); box.exec()
            if box.clickedButton() is btn_fix:
                subs=auto_fix(subs)
                left=[x for x in validate_subs(subs) if x[0]=='lỗi']
                self.status.setText(f"Đã tự sửa: còn {len(left)} lỗi sau khi sửa.")
            elif box.clickedButton() is not btn_anyway: return
        default=str(Path(self.vi_path).with_suffix(''))+".synced.srt"
        p,_=QFileDialog.getSaveFileName(self,"Lưu phụ đề đã khớp",default,"Subtitle (*.srt)")
        if p: write_srt(subs,p); QMessageBox.information(self,"Xong",f"Đã lưu:\n{p}")

if __name__=="__main__":
    app=QApplication(sys.argv); w=MainWindow(); w.show(); sys.exit(app.exec())
