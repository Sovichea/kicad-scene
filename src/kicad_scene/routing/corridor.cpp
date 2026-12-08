#include <vector>
#include <queue>
#include <cmath>
#include <limits>
#include <algorithm>
#include <cstdint>
// Reverse-distance heuristic for the entire permitted layer graph. Existing
// clearance masks and via legality are the only geometric inputs. Search does
// not authorize In1.Cu or relax per-net permissions.
extern "C" int corridor_multi_heading(const uint8_t* blocked,const uint8_t* via,int W,int H,int sx,int sy,int sl,int tx,int ty,int tl,int allow,int* out,int cap,const float* costs,int sh,int th,int max_turn){
 if(sh<0||sh>8||th<0||th>8||max_turn<0||max_turn>2)return 0;
 if(!blocked||!via||!out||!costs||W<=0||H<=0||cap<=0||allow<0||allow>2||sl<0||tl<0||sl>allow||tl>allow||sx<0||sx>=W||sy<0||sy>=H||tx<0||tx>=W||ty<0||ty>=H)return 0;
 for(int i=0;i<7;i++)if(!std::isfinite(costs[i])||costs[i]<0)return 0;
 if(costs[0]<=0||costs[0]!=costs[1]||costs[2]<=costs[0]||costs[3]<=0)return 0;
 if(int64_t(W)*H>2000000)return 0; // bounded experimental memory
 const int N=W*H,K=9,M=(allow+1)*N,start=sl*N+sy*W+sx,target=tl*N+ty*W+tx;
 if(blocked[start]||blocked[target])return 0;
 const int dx[]={1,1,0,-1,-1,-1,0,1},dy[]={0,1,1,1,0,-1,-1,-1};
 auto next=[&](int u,int k){int l=u/N,rem=u%N,x=rem%W,y=rem/W,nx=x+dx[k],ny=y+dy[k];if(nx<0||nx>=W||ny<0||ny>=H)return -1;int v=l*N+ny*W+nx;if(blocked[v]||((k&1)&&(blocked[l*N+y*W+nx]||blocked[l*N+ny*W+x])))return -1;return v;};
 auto step=[&](int k,int l){return ((k&1)?1.4142135623730951f:1.f)*costs[l];};
 auto transition=[&](int a,int b){return costs[3]+((a==2||b==2)?costs[4]:0.f);};
 struct Node {float f,g;int id;bool operator>(const Node& o)const{return f>o.f||(f==o.f&&(g<o.g||(g==o.g&&id>o.id)));}};
 const float inf=std::numeric_limits<float>::infinity();
 std::vector<float> field(M,inf);std::priority_queue<Node,std::vector<Node>,std::greater<Node>> q;
 field[target]=0;q.push({0,0,target});
 while(!q.empty()){auto a=q.top();q.pop();if(a.g>field[a.id])continue;int l=a.id/N,r=a.id%N;
 auto relax=[&](int v,float g){if(g<field[v]){field[v]=g;q.push({g,g,v});}};
 for(int k=0;k<8;k++){int v=next(a.id,k);if(v>=0)relax(v,a.g+step(k,l));}
 if(via[r])for(int nl=0;nl<=allow;nl++)if(nl!=l&&!blocked[nl*N+r])relax(nl*N+r,a.g+transition(l,nl));
 }
 if(!std::isfinite(field[start]))return 0;
 std::vector<float> dist(M*K,inf);std::vector<int> prev(M*K,-1);
 int initial=start*K+sh,goal=-1;dist[initial]=0;q.push({field[start],0,initial});
 while(!q.empty()){auto a=q.top();q.pop();if(a.g>dist[a.id])continue;int u=a.id/K,heading=a.id%K,l=u/N,r=u%N;if(u==target&&(th==8||(heading!=8&&std::min(std::abs(heading-th),8-std::abs(heading-th))<=max_turn))){goal=a.id;break;}
 auto relax=[&](int cell,int k,float g){int id=cell*K+k;if(g<dist[id]&&std::isfinite(field[cell])){dist[id]=g;prev[id]=a.id;q.push({g+field[cell],g,id});}};
 for(int k=0;k<8;k++){int v=next(u,k);if(v<0)continue;int turn=heading==8?0:std::min(std::abs(k-heading),8-std::abs(k-heading));if(turn>max_turn)continue;relax(v,k,a.g+step(k,l)+(turn?costs[5]+costs[6]*(turn-1):0));}
 if(via[r]&&heading!=8&&!(u==start&&sh!=8))for(int nl=0;nl<=allow;nl++)if(nl!=l&&!blocked[nl*N+r])relax(nl*N+r,8,a.g+transition(l,nl));
 }
 if(goal<0)return 0;std::vector<int> path;for(int id=goal;id>=0;id=prev[id])path.push_back(id/K);if(path.back()!=start||(int)path.size()>cap)return 0;std::reverse(path.begin(),path.end());std::copy(path.begin(),path.end(),out);return int(path.size());
}

extern "C" int corridor_multi(const uint8_t* blocked,const uint8_t* via,int W,int H,int sx,int sy,int sl,int tx,int ty,int tl,int allow,int* out,int cap,const float* costs){
 return corridor_multi_heading(blocked,via,W,H,sx,sy,sl,tx,ty,tl,allow,out,cap,costs,8,8,2);
}
