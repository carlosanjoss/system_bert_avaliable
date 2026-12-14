"""Materializa os quatro modelos em checkpoint/ para transferência sem cache."""
import shutil
from prepare_models import ROOT, prepare, model_spec, verify

def export():
    target = ROOT/"checkpoint"
    target.mkdir(exist_ok=True)
    for layer in (1,2,4,3):
        source = prepare(layer)
        if layer == 3:
            dest = target/"model.pt"
            if source != dest:
                copy_file(source,dest)
            verify(dest)
        else:
            repo,revision,files = model_spec(layer)
            folder = target/revision
            folder.mkdir(exist_ok=True)
            if source != folder:
                for name in files:
                    copy_file(source/name, folder/name)
        print(f"Camada {layer} pronta.",flush=True)

def copy_file(source,dest):
    temp=dest.with_suffix(dest.suffix+".part")
    shutil.copyfile(source,temp)
    temp.replace(dest)

if __name__ == "__main__":
    export()

