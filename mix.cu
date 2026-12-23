extern "C" __global__ void densities(const double *x,const double *u, double *k, double *sum, int N,int d,int q,int start,double h) {
 int row=blockIdx.x;
 int i=start+row/q;
 const double* nz=u+(row%q)*d;
 __shared__ double partial[128];
 double s=0.;
 for(int j=threadIdx.x;j<N;j+=128){
   double t=0;
   for(int f=0;f<d;++f){
     double delta=(x[i*d+f]-x[j*d+f])/h;
     t+=delta*(delta+2.*nz[f]);
   }
   double z=exp(-.5*t);
   k[row*N+j]=z;
   s+=z;
 }
 partial[threadIdx.x]=s;
 __syncthreads();
 for(int stride=64;stride;stride>>=1){
   if(threadIdx.x<stride)partial[threadIdx.x]+=partial[threadIdx.x+stride];
   __syncthreads();
 }
 if(!threadIdx.x)sum[row]=partial[0];
}
extern "C" __global__ void finish(const double *mix,const double *sum,const double *sign,const double *inv,double *out,int start,int q,int R,int uniform){
 int j=blockIdx.x*32+threadIdx.x;
 int i=blockIdx.y;
 int r=threadIdx.y;
 double w=j<R?sign[(start+i)*R+j]:0.;
 double l=0.,m=0.;
 if(j<R && w!=0.) {
  for(int a=r;a<q/2;a+=16) {
    int idx=i*q+a;
    double v=mix[idx*(uniform?R:2*R)+j],t=mix[(idx+q/2)*(uniform?R:2*R)+j];
    if(uniform){
      if(w>0){
        double s=sum[idx],f=sum[idx+q/2];
        v=s-v;t=f-t;
        if(v<1e-8*s || t<1e-8*f){v=-1;t=-1;}
      }
    }else if(w>0){
      v=mix[idx*(2*R)+j+R];t=mix[(idx+q/2)*(2*R)+j+R];
    }
    double lv=log(v);if (a<(q==65536?q/4:q/2)) l+=lv; m+=(q==65536?lv:0.)+log(t);
  }
 }
 __shared__ double acc[2][16][32];
 acc[0][r][threadIdx.x]=l; acc[1][r][threadIdx.x]=m;
 __syncthreads();
 for(int k=8;k;k>>=1){
  if(r<k){
    acc[0][r][threadIdx.x]+=acc[0][r+k][threadIdx.x];
    acc[1][r][threadIdx.x]+=acc[1][r+k][threadIdx.x];
  }
  __syncthreads();
 }
 if(j<R && r==0){
   double a=acc[0][0][threadIdx.x], b=acc[1][0][threadIdx.x];
   double factor=uniform?inv[j+(w>0?R:0)]:0.;
   out[(i*2)*R+j]=w*((q==65536?4:2)*a/q+factor);
   out[(i*2+1)*R+j]=w*((q==65536?b:a+b)/q+factor);
 }
}
