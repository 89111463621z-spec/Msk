import sys,time,torch,numpy as np,spandrel
from PIL import Image
m=spandrel.ModelLoader().load_from_file(sys.argv[1]).eval()
im=np.asarray(Image.open(sys.argv[2]).convert('RGB')).astype(np.float32)/255
t=torch.from_numpy(im).permute(2,0,1)[None]
s=time.time()
with torch.no_grad(): o=m(t)
print('sec',round(time.time()-s,1))
Image.fromarray((o[0].permute(1,2,0).clamp(0,1).numpy()*255).round().astype(np.uint8)).save(sys.argv[3])
