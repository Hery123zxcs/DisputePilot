from collections import Counter
from datetime import timedelta
import streamlit as st
from .clock import now

def dashboard(items, states, records):
    names = ['案件总数','待处理案件','待人工审核','已完成案件']
    groups = Counter(3 if s=='exported' else 2 if s in ('ready_for_review','manual_review') else 1 for s in states)
    totals = [len(items),groups[1],groups[2],groups[3]]
    icons = ['M3 5h7l2 3h9v12H3Z','M12 3a9 9 0 1 0 .01 0M12 7v6l4 2','M4 4h16v16H4ZM8 12l3 3 5-6','M3 12l6 6L21 6']
    cards = ''.join(f'<div class="dp-panel dp-stat"><span class="dp-icon"><svg width="24" height="24" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" fill="none"><path d="{icon}"/></svg></span><div>{name}<b>{n}</b></div></div>' for name,n,icon in zip(names,totals,icons))
    colors = ['#087F78','#D99A35','#16866F']
    start=0
    slices=[]
    legend=''
    for label,n,color in zip(names[1:],totals[1:],colors):
        end=start+100*n/max(len(items),1)
        slices.append(f'{color} {start}% {end}%')
        start=end
        legend+=f'<div style="margin:10px 0;font-size:14px"><span style="color:{color}">●</span> {label}　<b>{n}</b></div>'
    days=[(now().date()-timedelta(days=i)).isoformat() for i in reversed(range(7))]
    opened=Counter(x['case']['opened_at'][:10] for x in items)
    updates=Counter(r['updated'][:10] for r in records)
    peak=max([1]+[max(opened[d],updates[d]) for d in days])
    bars=''
    for day in days:
        bars+=f'<div title="{day} · 新增 {opened[day]} · 任务 {updates[day]}">'
        for n,c in [(opened[day],'#9BD5CC'),(updates[day],'#087F78')]:
            bars+=f'<i style="height:{90*n/peak}%;background:{c}"></i>'
        bars+=f'<small>{day[5:]}</small></div>'
    st.markdown(f"""<div class="dp-grid">{cards}</div><div class="dp-charts">
<div class="dp-panel"><b>案件处理趋势</b>　<small>近 7 天　<span style="color:#76BFB5">■</span> 新增案件　<span style="color:#087F78">■</span> 任务更新</small><div class="dp-bars">{bars}</div><small>新增 {sum(opened[d] for d in days)} 件 · 按任务最后更新时间统计 {sum(updates[d] for d in days)} 次</small></div>
<div class="dp-panel"><b>案件状态分布</b><div class="dp-row"><div class="dp-ring" style="background:conic-gradient({','.join(slices)})"><b>{len(items)}</b></div><div>{legend}</div></div><small>已完成仅计入已导出案件</small></div></div>""",unsafe_allow_html=True)
