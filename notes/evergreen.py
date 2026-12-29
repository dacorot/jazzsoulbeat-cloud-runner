"""Deterministic extensions for private previews. Keep source and key order append-only."""
from pathlib import Path
import hashlib
import json
import re
from queue_refill import norm, require

# Public domain World English Bible, https://ebible.org/web/
# Plain verse text from engwebp USFM, source archive SHA-256
# b9d3c346ca744451a0061599d800125107ac5ffbfda0a45cbb3a068e3c00c003
WEB = 'cfc954219eb6db54b6ab5ab71a48af67cd5c2ab3af81f641ff850d065f3a438d'
BOOKS = {'PSA':'Psalm','MAT':'Matthew','MRK':'Mark','LUK':'Luke','ISA':'Isaiah'}
# Whole psalms or bounded readings. No generated dialogue.
READINGS = (
 ('MAT',7,24,27,'Two Foundations'), ('PSA',121,1,None,'Keeper of Israel'),
 ('MRK',4,26,29,'The Growing Seed'), ('PSA',126,1,None,'Sowing in Tears'),
 ('LUK',15,8,10,'The Lost Coin'), ('PSA',100,1,None,'Gates of Gratitude'),
 ('MAT',20,29,34,'Outside Jericho'), ('PSA',114,1,None,'Water from Rock'),
 ('MRK',10,13,16,'A Blessing for Children'), ('PSA',133,1,None,'Living in Unity'),
 ('MAT',13,31,33,'Seed and Yeast'), ('PSA',127,1,None,'Building the House'),
 ('LUK',5,12,14,'A Healing Touch'), ('PSA',130,1,None,'Out of the Depths'),
 ('ISA',40,28,31,'Wings Like Eagles'), ('PSA',93,1,None,'Mightier Than the Sea'),
 ('PSA',13,1,None,'How Long'), ('PSA',15,1,None,'The Holy Hill'),
 ('PSA',120,1,None,'A Plea for Peace'), ('PSA',123,1,None,'Looking for Mercy'),
 ('PSA',125,1,None,'Mountains Around Zion'), ('PSA',128,1,None,'Around the Table'),
 ('PSA',150,1,None,'Every Breath'), ('PSA',70,1,None,'A Prayer for Help'),
)

def scripture():
    raw=Path(__file__).with_name('web-verses.json').read_bytes()
    require(hashlib.sha256(raw).hexdigest()==WEB,'WEB checksum')
    return json.loads(raw)

def readings():
    source=scripture()
    for code,ch,first,last,title in READINGS:
        prefix=f'{code} {ch}:'
        end=last or max(int(k.split(':')[1]) for k in source if k.startswith(prefix))
        text=' '.join(source[prefix+str(v)] for v in range(first,end+1))
        ref=f'{BOOKS[code]} {ch}'+(f':{first}–{end}' if last else '')
        yield [title,ref,text]

def verify_reading(row, source):
    title,ref,text=row
    match=re.fullmatch(r'(\w+) (\d+)(?::(\d+)–(\d+))?',ref)
    require(match is not None,'invalid passage')
    book,ch,start,end=match.groups()
    code,=[k for k,v in BOOKS.items() if v==book]
    verses={int(k.split(':')[1]):v for k,v in source.items() if k.startswith(code+' '+ch+':')}
    lo,hi=int(start or 1),int(end or max(verses))
    require((code,int(ch),lo,hi if end else None,title) in READINGS,'unlisted reading')
    require(text==' '.join(verses[i] for i in range(lo,hi+1)),'verse mismatch')
    require(text.endswith(('.','?','!','”')) and text.count('“')==text.count('”'),'fragment')

# Each experiment names a different physical or mathematical relationship.
# slug, title, axes, unit, rule, input, exact output, hook, explanation, limitation
EXPERIMENTS = (
 ('clock','Clock cycles','Clock rate in megahertz','CYCLES IN 10 MICROSECONDS','MHz × 10',
  [1,4,8,16],[10,40,80,160],'How many clock ticks fit into a tiny slice of time?',
  'A megahertz means one million cycles per second. In a single microsecond, the number of cycles equals the rate in megahertz.',
  'A clock tick is not a finished instruction. Different processors can do very different amounts of work in one cycle.'),
 ('led','LED current','Resistance in ohms','CURRENT IN MILLIAMPS','2 V ÷ ohms × 1000',
  [100,200,400,500],[20,10,5,4],'Why does a larger resistor dim a small indicator light?',
  'Assume exactly two volts across a resistor in series with the light. Divide that voltage by resistance to get current in amperes.',
  'Real diodes change their voltage with temperature and current. This simplified calculation describes the resistor, not the brightness of the light.'),
 ('bits','Color codes','Bits per channel','POSSIBLE LEVELS','2 raised to the bit count',
  [2,4,6,8],[4,16,64,256],'Why do gradients sometimes look like strips of paint?',
  'Each extra bit doubles the number of distinct codes for a single color channel. The chart counts every code, including zero.',
  'More levels can make transitions smoother. A display cannot recover shades that were already lost when the image was recorded.'),
 ('sampling','Sample spacing','Sample rate in kilohertz','MICROSECONDS PER SAMPLE','1000 ÷ kHz',
  [5,10,20,40],[200,100,50,25],'How long does a sensor wait between measurements?',
  'A kilohertz represents a thousand samples every second. Divide a thousand by the rate in kilohertz to find the interval in microseconds.',
  'Shorter intervals reveal faster changes. They cannot fix an inaccurate sensor or remove noise that was present in the original signal.'),
 ('mirror','Mirror tilt','Tilt in degrees','REFLECTED BEAM TURN','Beam turn = twice the tilt',
  [1,3,5,10],[2,6,10,20],'How can a tiny mirror steer a beam across a large screen?',
  'Keep the incoming beam fixed and rotate a flat mirror in the plane of incidence. The reflected beam turns through twice the angle of the mirror.',
  'The angle alone does not tell you the distance across the screen. That distance also depends on how far the light travels.'),
 ('scan','Scan detail','Dots per inch','SAMPLES ACROSS 2 INCHES','2 inches × dots per inch',
  [75,150,300,600],[150,300,600,1200],'Can a scanner see more detail just by changing a setting?',
  'Take a strip of paper two inches wide. Multiply its width by the number of sampling positions per inch along one row.',
  'These are sample counts, not a guarantee of sharpness. Interpolation can add positions without capturing extra detail from the paper.'),
 ('heat','Resistor heat','Current in amperes','POWER IN WATTS','Current squared × 2 ohms',
  [1,2,3,4],[2,8,18,32],'Why can doubling the current make a wire so much hotter?',
  'For a fixed resistance of two ohms, multiply the current by itself and then by two. The result is power dissipated as heat.',
  'Power is not temperature. The final temperature also depends on the material, airflow, and how easily heat escapes to the surroundings.'),
 ('spring','Spring energy','Stretch in cm','ENERGY IN MILLIJOULES','Spring stiffness 20 N/m',
  [1,2,3,4],[1,4,9,16],'What makes a windup mechanism store more energy as you stretch a spring?',
  'For an ideal linear spring, multiply half the stiffness by the square of the stretch in meters. The chart converts joules to millijoules.',
  'This comparison assumes the spring stays within its elastic range. Stretching it too far can permanently change its shape and behavior.'),
 ('radio','Radio waves','Frequency in megahertz','WAVELENGTH IN METERS','About 300 ÷ MHz',
  [30,60,100,150],[10,5,3,2],'Why do different radio bands use different antenna sizes?',
  'A radio wave travels about three hundred million meters per second in vacuum. Divide that speed by frequency to find the wavelength.',
  'An antenna can use a fraction of a wavelength. Its actual dimensions depend on its design and on the materials around it.'),
 ('packet','Packet cost','Payload in bytes','HEADER SHARE IN PERCENT','40 byte header ÷ total',
  [40,120,360,760],[50,25,10,5],'How much of a network packet is actually your message?',
  'Assume a fixed header of forty bytes. Add it to the payload, then divide the header size by that total and express it as a percentage.',
  'Larger packets spread the overhead across more data. This example ignores extra network layers, retransmissions, and limits on packet size.'),
 ('robot','Robot steps','Steps per revolution','DEGREES PER STEP','360 ÷ steps per turn',
  [12,24,60,120],[30,15,6,3],'How does a robot turn a digital pulse into a precise angle?',
  'A full rotation covers three hundred and sixty degrees. Divide that circle into equal steps to find how far each step turns the shaft.',
  'Small steps improve the commanded resolution. Mechanical play and missed steps can still make the actual position different from the target.'),
 ('optics','Light capture','Opening diameter in mm','RELATIVE OPENING AREA','Area relative to 1 mm',
  [1,2,3,4],[1,4,9,16],'Why can a slightly wider opening admit much more light?',
  'Compare circular openings under uniform illumination. The area grows with the square of the diameter. We use the smallest opening as our reference.',
  'This describes the light reaching the opening. Lens transmission and exposure time also affect how much light eventually reaches the sensor.'),
)

def lessons():
    equations=(lambda x:x*10,lambda x:2000/x,lambda x:2**x,lambda x:1000/x,
               lambda x:2*x,lambda x:2*x,lambda x:2*x*x,lambda x:10*x*x*1000/10000,
               lambda x:300/x,lambda x:4000/(40+x),lambda x:360/x,lambda x:x*x)
    for spec,calc in zip(EXPERIMENTS,equations,strict=True):
        slug,name,axis,unit,rule,inputs,expected,hook,explain,limit=spec
        values=[int(calc(x)) for x in inputs]
        require(values==expected and all(calc(x)==y for x,y in zip(inputs,values)),'calculation')
        result=(f'The horizontal labels show {axis.lower()}. At {inputs[0]}, the result is {values[0]}. '
                f'At {inputs[-1]}, it is {values[-1]}.')
        yield dict(key='lesson@'+slug,name=name,tag=axis,unit=unit,rule=rule,
                   gaps=values,labels=list(map(str,inputs)),lines=[hook,explain,result,limit],
                   sources=[f'Worked example: {rule}, inputs {inputs}, outputs {values}'])

def span(ref):
    match=re.fullmatch(r'(.+?)\s+(\d+)(?::(\d+)(?:[–-](\d+))?)?',ref.strip())
    require(match is not None,'unsupported passage')
    book,ch,start,end=match.groups()
    return norm(book),int(ch),int(start or 1),int(end or start or 999)

def overlaps(a,b):
    return a[:2]==b[:2] and max(a[2],b[2])<=min(a[3],b[3])

def extension(channel, established):
    """Stable virtual tail. Never reorder it based on the number already delivered."""
    story=channel=='tales'
    source=scripture() if story else None
    def fields(row):
        return row if story else (row['name'],row['key'],' '.join(row['lines']))
    seen=[set(),set(),set()]
    spans=[]
    for row in established:
        for group,value in zip(seen,fields(row)):
            group.add(norm(value))
        if story:spans.append(span(row[1]))
    out=[]
    for row in readings() if story else lessons():
        if story:
            verify_reading(row,source)
            passage=span(row[1])
            if any(overlaps(passage,old) for old in spans):continue
        name,key,script=fields(row)
        require(65<=len(script.split())<=110 and len(name)<=(25 if story else 19),'invalid extension')
        tokens=list(map(norm,(name,key,script)))
        if any(value in group for group,value in zip(seen,tokens)):continue
        for group,value in zip(seen,tokens):group.add(value)
        if story:spans.append(passage)
        out.append(row)
    return out

def reading_info(row):
    if not any(r[4]==row[0] for r in READINGS):
        return {}
    verify_reading(row,scripture())
    return dict(format='web-reading',source_sha256=WEB)
