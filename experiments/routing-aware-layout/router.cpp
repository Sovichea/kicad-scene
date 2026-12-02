#include <vector>
#include <queue>
#include <cmath>
#include <cstdint>
#include <algorithm>
// Heading is part of the state, so bends are penalized during search.
// Active indices: F.Cu, B.Cu, In2.Cu. In1.Cu is a protected reference.
extern "C" int route(const uint8_t* blocked,const uint8_t* via,int W,int H,int sx,int sy,int sl,int tx,int ty,int tl,int allow,int *out,int cap){
 const int N=W*H, K=9, total=3*N*K;
 if(sx<0||sx>=W||sy<0||sy>=H||tx<0||tx>=W||ty<0||ty>=H||blocked[sl*N+sy*W+sx]||blocked[tl*N+ty*W+tx])return 0;
 static std::vector<float> dist;static std::vector<int> prev;static std::vector<uint32_t> seen;static uint32_t gen=0;
 if(dist.size()!=size_t(total)){dist.resize(total);prev.resize(total);seen.assign(total,0);gen=0;}
 if(++gen==0){std::fill(seen.begin(),seen.end(),0);gen=1;}
 struct Q{float f,g;int id;bool operator>(const Q& o)const{return f>o.f||(f==o.f&&g<o.g);}};
 std::priority_queue<Q,std::vector<Q>,std::greater<Q>> pq;
 auto h=[&](int x,int y,int l){float a=std::abs(x-tx),b=std::abs(y-ty);return std::max(a,b)+.41421356f*std::min(a,b)+(l!=tl?30.f:0.f);};
 int start=(sl*N+sy*W+sx)*K+8,goal=-1;seen[start]=gen;dist[start]=0;prev[start]=-1;pq.push({h(sx,sy,sl),0,start});
 const int dx[]={1,1,0,-1,-1,-1,0,1},dy[]={0,1,1,1,0,-1,-1,-1};
 auto add=[&](int v,float nd,int u,int x,int y,int l){if(seen[v]!=gen||nd<dist[v]-1e-5){seen[v]=gen;dist[v]=nd;prev[v]=u;pq.push({nd+h(x,y,l),nd,v});}};
 int expanded=0;while(!pq.empty()){
  Q q=pq.top();pq.pop();int u=q.id;if(q.g>dist[u]+1e-5)continue;
  int cell=u/K,dir=u%K,l=cell/N,rem=cell%N,x=rem%W,y=rem/W;
  if(x==tx&&y==ty&&l==tl){goal=u;break;}
  if(++expanded>1800000)break;
  for(int k=0;k<8;k++){
   int nx=x+dx[k],ny=y+dy[k];if(nx<0||nx>=W||ny<0||ny>=H)continue;
   int v=l*N+ny*W+nx;if(blocked[v])continue;
   if((k&1)&&(blocked[l*N+y*W+nx]||blocked[l*N+ny*W+x]))continue;
   int turn=dir==8?0:std::min(std::abs(k-dir),8-std::abs(k-dir));
   if(turn>=3)continue;
   float c=((k&1)?1.41421356f:1.f)*(l==2?1.65f:l==1?1.05f:1.f)+(turn?5.f+3.f*(turn-1):0.f);
   add(v*K+k,q.g+c,u,nx,ny,l);
  }
  if(allow&&via[rem])for(int nl=0;nl<(allow==2?3:2);nl++){if(nl==l||blocked[nl*N+rem])continue;add((nl*N+rem)*K+8,q.g+30.f+(nl==2||l==2?12.f:0.f),u,x,y,nl);}
 }
 if(goal<0)return 0;std::vector<int> path;for(int u=goal;u!=-1;u=prev[u]){path.push_back(u/K);if(u==start)break;}
 if((int)path.size()>cap)return 0;std::reverse(path.begin(),path.end());std::copy(path.begin(),path.end(),out);return path.size();
}
