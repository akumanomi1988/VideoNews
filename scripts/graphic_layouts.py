"""Deterministic NewSphere layout geometry, shared by stills and motion layers."""
import math

# Shared NewSphere ink-and-cel palette for deterministic explanatory graphics.
PAPER = '#F3E8D2'
CARD = '#FFF8E9'
INK = '#382F28'
TEAL = '#668F88'
MUSTARD = '#D5A13B'
TERRACOTTA = '#BF654D'
MUTED_INK = '#74685A'
ACCENTS = (TEAL, TERRACOTTA, MUSTARD)


def boxes(spec,w,h):
    n=len(spec.items);m=w*.075;top=h*.27;bottom=h*.76;gap=w*.025
    kind=spec.kind
    if kind=='comparison':
        cols=2 if w>h else 1
    elif kind in ('process_diagram','timeline'):
        cols=n if w>h else 1
    elif kind in ('flow_diagram','scientific_schematic'):
        cols=min(3,n) if w>h else min(2,n)
    elif kind=='fact_card':cols=2 if n>1 else 1
    else:cols=1
    rows=math.ceil(n/cols);cw=(w-2*m-gap*(cols-1))/cols;ch=(bottom-top-gap*(rows-1))/rows
    if kind=='geographic_map':cw=w*.38
    return [(round(m+(i%cols)*(cw+gap)),round(top+(i//cols)*(ch+gap)),round(cw),round(ch)) for i in range(n)]


def wrapped(draw,text,font,width):
    lines=[];current=''
    for word in text.split():
        candidate=(current+' '+word).strip()
        if draw.textbbox((0,0),candidate,font=font)[2]>width:
            if not current:raise ValueError('A word is too wide for this layout')
            lines.append(current);current=word
        else:current=candidate
    return lines+[current]


def item(draw,spec,index,box,font):
    x,y,w,h=box;entry=spec.items[index]
    draw.rounded_rectangle((x+7,y+8,x+w+7,y+h+8),radius=22,fill='#D9CBB2')
    if spec.kind=='scientific_schematic':
        draw.ellipse((x,y,x+w,y+h),fill=CARD,outline=INK,width=5)
    else:
        draw.rounded_rectangle((x,y,x+w,y+h),radius=24,fill=CARD,outline=INK,width=4)
    size=34 if spec.aspect_ratio=='16:9' else 32
    lines=wrapped(draw,entry.label,font(size),w-36)
    extra=(80 if spec.kind=='fact_card' and entry.value is not None else
           40 if spec.kind=='comparison' else 26 if spec.kind=='timeline' else
           22 if spec.kind in ('flow_diagram','process_diagram') else 0)
    if len(lines)*(size+8)+extra>h-30:raise ValueError('Too much text for graphic layout')
    if spec.kind=='timeline':
        draw.ellipse((x+14,y+12,x+38,y+36),fill=MUSTARD,outline=INK,width=3);y+=26
    if spec.kind=='comparison':
        draw.rounded_rectangle((x+12,y+12,x+58,y+58),radius=22,fill=ACCENTS[index%len(ACCENTS)],outline=INK,width=2)
        draw.text((x+35,y+35),f'{index+1}',font=font(24),fill=CARD,anchor='mm');y+=64
    if spec.kind=='fact_card' and entry.value is not None:
        draw.text((x+18,y+18),f'{entry.value:g} {spec.unit}',font=font(60),fill=TERRACOTTA,stroke_width=1,stroke_fill=INK);y+=80
    if spec.kind=='scientific_schematic':
        y+=max(0,(h-len(lines)*(size+8))/2-14)
        x+=w*.1;w*=.8
    if spec.kind in ('process_diagram','flow_diagram'):
        draw.ellipse((x+12,y+8,x+46,y+42),fill=ACCENTS[index%len(ACCENTS)],outline=INK,width=2)
        draw.text((x+29,y+25),str(index+1),font=font(20),fill=CARD,anchor='mm');y+=28
    for line in lines:
        draw.text((x+18,y+14),line,font=font(size),fill=INK);y+=size+8
    if spec.kind=='statistical_chart':
        maximum=max(v.value for v in spec.items) or 1.
        value_font=font(26)
        value_labels=[f'{datum.value:g} {spec.unit}' for datum in spec.items]
        value_width=max(draw.textlength(label,font=value_font) for label in value_labels)
        length=max(1,w-max(220,value_width+56))*entry.value/maximum
        draw.rounded_rectangle((x+18,y+8,x+18+max(1,length),y+34),radius=12,fill=ACCENTS[index%len(ACCENTS)],outline=INK,width=2)
        draw.text((x+w-18,y),value_labels[index],font=value_font,fill=INK,anchor='rt')


def connections(draw,spec,positions,font):
    relations=spec.relations
    if spec.kind in ('timeline','process_diagram'):
        relations=[{'source':i,'target':i+1,'label':''} for i in range(len(positions)-1)]
    for rel in relations:
        a=positions[rel['source']];b=positions[rel['target']]
        start=(a[0]+a[2]/2,a[1]+a[3]/2);end=(b[0]+b[2]/2,b[1]+b[3]/2)
        dx=end[0]-start[0];dy=end[1]-start[1];length=math.hypot(dx,dy)
        if not length:continue
        ux,uy=dx/length,dy/length
        sa=min(a[2]/2/max(abs(ux),1e-8),a[3]/2/max(abs(uy),1e-8))
        sb=min(b[2]/2/max(abs(ux),1e-8),b[3]/2/max(abs(uy),1e-8))
        p=(start[0]+ux*sa,start[1]+uy*sa);q=(end[0]-ux*sb,end[1]-uy*sb)
        draw.line((*p,*q),fill=INK,width=6)
        draw.polygon([q,(q[0]-ux*15-uy*7,q[1]-uy*15+ux*7),(q[0]-ux*15+uy*7,q[1]-uy*15-ux*7)],fill=INK)
        if rel['label']:draw.text(((p[0]+q[0])/2,(p[1]+q[1])/2),rel['label'],font=font(19),fill=INK,anchor='mm')
