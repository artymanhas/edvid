"""Apply preview choices to a project's render data, preserving timing and approved media."""
from pathlib import Path
import argparse
import copy
import json
import time

PREMIUM = {'premium-clean','premium-editorial','premium-fashion','premium-bold','premium-marker','premium-focus'}
CAPTIONS = PREMIUM | {'karaoke','stacked','scatter','simples','serifada','classica','none'}
TRANSITIONS = {'none','dissolve','fade-black','slide','iris','zoom-blur','glitch','light-leak'}
HIGHLIGHTS = {'none','color','underline','marker','pop','outline','pencil-orange','pencil-beige','pencil-double-orange','pencil-double-beige','pencil-box-orange','pencil-box-beige'}

def bounded(value, default, low, high):
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, (float,int)) or not low <= value <= high:
        raise ValueError(f'Valor fora do intervalo {low} a {high}: {value}')
    return value

def apply(data, style):
    result = copy.deepcopy(data)
    caption = style.get('captions', data.get('captions',{}).get('style','karaoke'))
    if caption not in CAPTIONS:
        raise ValueError(f'Estilo de legenda desconhecido: {caption}')
    motion = style.get('motion') or {}
    transition = motion.get('transition','none')
    if transition not in TRANSITIONS:
        raise ValueError(f'Transicao desconhecida: {transition}')
    highlight = style.get('highlight') or {}
    treatment = highlight.get('style','none')
    if treatment not in HIGHLIGHTS:
        raise ValueError(f'Destaque desconhecido: {treatment}')
    words = highlight.get('words') or []
    if not isinstance(words,list) or len(words)>50 or any(not isinstance(w,str) or len(w)>100 for w in words):
        raise ValueError('Use uma lista de ate 50 palavras de destaque')
    accent = style.get('accent','#ff5200')
    import re
    if not isinstance(accent,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',accent):
        raise ValueError('Cor invalida; use #RRGGBB')
    solo_outline = style.get('soloOutline', data.get('captions',{}).get('soloOutline','green'))
    if solo_outline not in {'green','orange','beige','matheus','blackout','rafaela'}:
        raise ValueError('Cor do contorno da palavra grande invalida')
    # 'solo' = selected words in Poppins Black (the big-word look of the original Empilhada)
    font = highlight.get('font', data.get('captions',{}).get('highlight',{}).get('font'))
    if font not in (None,'solo'):
        raise ValueError('Fonte de destaque invalida')
    fill = highlight.get('fill', data.get('captions',{}).get('highlight',{}).get('fill'))
    if fill not in (None,'accent'):
        raise ValueError('Preenchimento de destaque invalido')
    typography = style.get('typography') or {}
    result.setdefault('captions',{}).update(style=caption, enabled=caption!='none', soloOutline=solo_outline,
        highlight={'style':treatment,'words':words,'color':accent,**({'font':font} if font else {}),**({'fill':fill} if fill else {})},
        typography={'scale':bounded(typography.get('scale'),1,.6,1.5),'position':bounded(typography.get('position'),.21,.08,.65)})
    sound = style.get('soundDesign', data.get('soundDesign'))
    if sound is not None:
        if not isinstance(sound,dict) or sound.get('profile','blackout') not in {'matheus','blackout','rafaela'} or sound.get('mode','off') not in {'off','discreet','marked'}:
            raise ValueError('Conjunto ou presenca sonora invalida')
        for flag in ('transitions','highlights'):
            if flag in sound and not isinstance(sound[flag],bool):
                raise ValueError('Controle sonoro deve ser verdadeiro ou falso')
        result['soundDesign']={'profile':sound.get('profile','blackout'),'mode':sound.get('mode','off'),'volume':bounded(sound.get('volume'),.65,0,1),'transitions':sound.get('transitions',True),'highlights':sound.get('highlights',True)}
    result['motion'] = {'transition':transition,'durationSec':bounded(motion.get('durationSec'),.3,.08,.8),'intensity':bounded(motion.get('intensity'),.6,0,1)}
    if transition != 'none':
        result['transitions'] = []
    # Explicit per-cut placement remains intact when changing only the visual treatment.
    if 'at' in data.get('motion',{}):
        result['motion']['at'] = data['motion']['at']
    return result

def save(path, data):
    old = path.read_bytes()
    new = (json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
    if old == new:
        return False
    versions = path.parent / 'style-versions'
    versions.mkdir(exist_ok=True)
    (versions / f'{path.stem}-{time.time_ns()}{path.suffix}').write_bytes(old)
    temp = path.with_name(path.name+'.style-tmp')
    temp.write_bytes(new)
    temp.replace(path)
    return True

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--edit-dir',type=Path,required=True)
    parser.add_argument('--edit-data',type=Path)
    parser.add_argument('--dry-run',action='store_true')
    args = parser.parse_args()
    style_path = args.edit_dir / 'preview_style.json'
    state_path = args.edit_dir / 'state.json'
    data_path = args.edit_data or args.edit_dir / 'remotion/public/edit-data.json'
    style = json.loads(style_path.read_text(encoding='utf-8-sig'))
    result = apply(json.loads(data_path.read_text(encoding='utf-8-sig')),style)
    if args.dry_run:
        print('Validado: legenda',result['captions']['style'],'; transicao',result['motion']['transition'])
        return
    changed = save(data_path,result)
    if state_path.exists():
        state = json.loads(state_path.read_text(encoding='utf-8-sig'))
        state.setdefault('style',{}).update(style)
        state['message'] = 'Estilo aplicado aos dados — aguardando render da Fase 2'
        save(state_path,state)
    print('Estilo aplicado; renderize a Fase 2 para ver no video.' if changed else 'Dados ja correspondem ao estilo escolhido.')

if __name__=='__main__':
    main()
