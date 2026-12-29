import json,sys
from pxr import Usd,UsdGeom
s=Usd.Stage.Open(sys.argv[1]); c=UsdGeom.XformCache(); result=[]
for p in Usd.PrimRange.Stage(s,Usd.TraverseInstanceProxies()):
 if p.IsA(UsdGeom.Mesh) and UsdGeom.Imageable(p).ComputeVisibility() != 'invisible':
  m=UsdGeom.Mesh(p); points=m.GetPointsAttr().Get() or []
  mat=c.GetLocalToWorldTransform(p)
  result.append(dict(name=p.GetName(),path=str(p.GetPath()),vertices=len(points),points=[list(v) for v in points],matrix=[[mat[j][i] for j in range(4)] for i in range(4)]))
json.dump(dict(meshes=result,up=str(UsdGeom.GetStageUpAxis(s)),meters=UsdGeom.GetStageMetersPerUnit(s)),open(sys.argv[2],'w'),indent=2)
