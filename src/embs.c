/* EMBS: blocking contiguous byte communication, synthetic payloads only. */
#include <mpi.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef SECURE_MPI
extern void init_crypto(void);
#define SEND MPI_SEC_Send
#define RECV MPI_SEC_Recv
#else
#define SEND MPI_Send
#define RECV MPI_Recv
#endif
#if defined(ENABLE_NONBLOCKING) || defined(ENABLE_WAIT)
#ifdef SECURE_MPI
#define ISEND MPI_SEC_Isend
#define IRECV MPI_SEC_Irecv
#define WAITALL MPI_SEC_Waitall
#else
#define ISEND MPI_Isend
#define IRECV MPI_Irecv
#define WAITALL MPI_Waitall
#endif
#endif
static void ck(int rc){if(rc!=MPI_SUCCESS)MPI_Abort(MPI_COMM_WORLD,1);}
static unsigned char pat(int i,int r,int j){return (unsigned char)(31u*i+17u*r+13u*j+7u);}
static void fill(unsigned char *p,int n,int r,int j){for(int i=0;i<n;i++)p[i]=pat(i,r,j);}
static void check(unsigned char *p,int n,int r,int j){for(int i=0;i<n;i++)if(p[i]!=pat(i,r,j)){fprintf(stderr,"DATA MISMATCH at %d\n",i);MPI_Abort(MPI_COMM_WORLD,2);}}
static void exchange(int rank,int peer,unsigned char *s,unsigned char *r,int n){
 MPI_Status st;
 if(rank%2==0){ck(SEND(s,n,MPI_BYTE,peer,10,MPI_COMM_WORLD));ck(RECV(r,n,MPI_BYTE,peer,11,MPI_COMM_WORLD,&st));}
 else{ck(RECV(r,n,MPI_BYTE,peer,10,MPI_COMM_WORLD,&st));ck(SEND(s,n,MPI_BYTE,peer,11,MPI_COMM_WORLD));}
}
#ifdef ENABLE_NONBLOCKING
/* Exactly one receive and one send, always completed in posting order.
 * Use real status storage: upstream secure Waitall reads receive counts.
 * Guard bytes detect nearby writes outside the application payload. */
static void nb_exchange(int peer,unsigned char *s,unsigned char *r,int n){
 MPI_Request req[2]; MPI_Status st[2];
 ck(IRECV(r,n,MPI_BYTE,peer,20,MPI_COMM_WORLD,&req[0]));
 ck(ISEND(s,n,MPI_BYTE,peer,20,MPI_COMM_WORLD,&req[1]));
 ck(WAITALL(2,req,st));
 if(req[0]!=MPI_REQUEST_NULL||req[1]!=MPI_REQUEST_NULL)MPI_Abort(MPI_COMM_WORLD,4);
}
static void guards(unsigned char *p,int n){
 for(int i=0;i<32;i++)if(p[i]!=0xa5||p[n+32+i]!=0xa5){
  fprintf(stderr,"DATA MISMATCH guard\n");MPI_Abort(MPI_COMM_WORLD,5);
 }
}
static void nb_check(int rank,int peer,unsigned char *s,unsigned char *r,int n,int seq){
 fill(s,n,rank,seq);
 for(int i=0;i<n;i++)r[i]=(unsigned char)~pat(i,peer,seq);
 nb_exchange(peer,s,r,n);
 check(r,n,peer,seq);check(s,n,rank,seq);
 guards(s-32,n);guards(r-32,n);
}
static int nonblocking(const char *test,int rank,int p,int n,int w,int it){
 if(p!=2||n<1||n>65536||w<0||it<1)return 2;
 int peer=rank^1;
#ifdef SECURE_MPI
 init_crypto();
#endif
 unsigned char *sb=malloc((size_t)n+64),*rb=malloc((size_t)n+64);
 if(!sb||!rb)MPI_Abort(MPI_COMM_WORLD,3);
 memset(sb,0xa5,(size_t)n+64);memset(rb,0xa5,(size_t)n+64);
 unsigned char *s=sb+32,*r=rb+32;
 /* 501 consecutive checked exchanges at small sizes cross the upstream 499-slot wrap. */
 if(!strcmp(test,"nbverify")){
  int rounds=n<=64?501:3;
  for(int j=0;j<rounds;j++)nb_check(rank,peer,s,r,n,j);
  ck(MPI_Barrier(MPI_COMM_WORLD));
  if(!rank)printf("EMBS_PASS,%d\n",n);
 }else{
  for(int j=0;j<3;j++)nb_check(rank,peer,s,r,n,j);
  fill(s,n,rank,7);
  for(int j=0;j<w;j++)nb_exchange(peer,s,r,n);
  /* Poison after warmup so a stale warmup result cannot pass the timed check. */
  for(int i=0;i<n;i++)r[i]=(unsigned char)~pat(i,peer,7);
  ck(MPI_Barrier(MPI_COMM_WORLD));
  double t=MPI_Wtime();
  for(int j=0;j<it;j++)nb_exchange(peer,s,r,n);
  double elapsed=MPI_Wtime()-t,maxelapsed=0;
  ck(MPI_Reduce(&elapsed,&maxelapsed,1,MPI_DOUBLE,MPI_MAX,0,MPI_COMM_WORLD));
  check(r,n,peer,7);check(s,n,rank,7);guards(sb,n);guards(rb,n);
  nb_check(rank,peer,s,r,n,9);
  ck(MPI_Barrier(MPI_COMM_WORLD));
  /* One concurrent two-way exchange per iteration, NOT half RTT. */
  if(!rank)printf("EMBS_RESULT,nonblocking,%d,%d,%d,%.9f,%.6f,%.6f\n",p,n,it,maxelapsed,maxelapsed*1e6/it,(double)p*n*it/maxelapsed/1e6);
 }
 free(sb);free(rb);return 0;
}
#endif
#ifdef ENABLE_WAIT
/* One outstanding receive and send. Secure Wait ONLY on receive, in posting order.
 * Ordinary Wait completes already encrypted send. Never secure-wait a send.
 * Real status and guard bytes required. */
static void wt_exchange(int peer,unsigned char *s,unsigned char *r,int n){
 MPI_Request req[2]; MPI_Status st[2];
 ck(IRECV(r,n,MPI_BYTE,peer,20,MPI_COMM_WORLD,&req[0]));
 ck(ISEND(s,n,MPI_BYTE,peer,20,MPI_COMM_WORLD,&req[1]));
#ifdef SECURE_MPI
 ck(MPI_SEC_Wait(&req[0],&st[0]));
#else
 ck(MPI_Wait(&req[0],&st[0]));
#endif
 ck(MPI_Wait(&req[1],&st[1]));
 if(req[0]!=MPI_REQUEST_NULL||req[1]!=MPI_REQUEST_NULL)MPI_Abort(MPI_COMM_WORLD,4);
}
static void wt_guards(unsigned char *p,int n){
 for(int i=0;i<32;i++)if(p[i]!=0xa5||p[n+32+i]!=0xa5){
  fprintf(stderr,"DATA MISMATCH guard\n");MPI_Abort(MPI_COMM_WORLD,5);
 }
}
static void wt_check(int rank,int peer,unsigned char *s,unsigned char *r,int n,int seq){
 fill(s,n,rank,seq);
 for(int i=0;i<n;i++)r[i]=(unsigned char)~pat(i,peer,seq);
 wt_exchange(peer,s,r,n);
 check(r,n,peer,seq);check(s,n,rank,seq);
 wt_guards(s-32,n);wt_guards(r-32,n);
}
static int wait_test(const char *test,int rank,int p,int n,int w,int it){
 if(p!=2||n<1||n>65536||w<0||it<1)return 2;
 int peer=rank^1;
#ifdef SECURE_MPI
 init_crypto();
#endif
 unsigned char *sb=malloc((size_t)n+64),*rb=malloc((size_t)n+64);
 if(!sb||!rb)MPI_Abort(MPI_COMM_WORLD,3);
 memset(sb,0xa5,(size_t)n+64);memset(rb,0xa5,(size_t)n+64);
 unsigned char *s=sb+32,*r=rb+32;
 /* 501 consecutive checked exchanges at small sizes cross the upstream 499-slot wrap. */
 if(!strcmp(test,"wtverify")){
  int rounds=n<=64?501:3;
  for(int j=0;j<rounds;j++)wt_check(rank,peer,s,r,n,j);
  ck(MPI_Barrier(MPI_COMM_WORLD));
  if(!rank)printf("EMBS_PASS,%d\n",n);
 }else{
  for(int j=0;j<3;j++)wt_check(rank,peer,s,r,n,j);
  fill(s,n,rank,7);
  for(int j=0;j<w;j++)wt_exchange(peer,s,r,n);
  /* Poison after warmup so a stale warmup result cannot pass the timed check. */
  for(int i=0;i<n;i++)r[i]=(unsigned char)~pat(i,peer,7);
  ck(MPI_Barrier(MPI_COMM_WORLD));
  double t=MPI_Wtime();
  for(int j=0;j<it;j++)wt_exchange(peer,s,r,n);
  double elapsed=MPI_Wtime()-t,maxelapsed=0;
  ck(MPI_Reduce(&elapsed,&maxelapsed,1,MPI_DOUBLE,MPI_MAX,0,MPI_COMM_WORLD));
  check(r,n,peer,7);check(s,n,rank,7);wt_guards(sb,n);wt_guards(rb,n);
  wt_check(rank,peer,s,r,n,9);
  ck(MPI_Barrier(MPI_COMM_WORLD));
  /* One concurrent two-way exchange per iteration, NOT half RTT. */
  if(!rank)printf("EMBS_RESULT,wait,%d,%d,%d,%.9f,%.6f,%.6f\n",p,n,it,maxelapsed,maxelapsed*1e6/it,(double)p*n*it/maxelapsed/1e6);
 }
 free(sb);free(rb);return 0;
}
#endif
#ifdef ENABLE_BROADCAST
#ifdef SECURE_MPI
#define BCAST MPI_SEC_Bcast
#else
#define BCAST MPI_Bcast
#endif
/* Root fixed to zero because upstream OpenSSL ignores the caller's root.
 * No secure Libsodium executable is built or launched by the runner. */
static void bc_guard(unsigned char *b,int n){
 for(int i=0;i<32;i++)if(b[i]!=0xa5||b[n+32+i]!=0xa5){
  fprintf(stderr,"DATA MISMATCH broadcast guard\n");MPI_Abort(MPI_COMM_WORLD,5);
 }
}
static void bc_prepare(unsigned char *p,int n,int rank,int seq){
 if(!rank)fill(p,n,0,seq);
 else for(int i=0;i<n;i++)p[i]=(unsigned char)~pat(i,0,seq);
}
static void bc_checked(unsigned char *b,int n,int rank,int seq){
 bc_prepare(b+32,n,rank,seq);
 ck(BCAST(b+32,n,MPI_BYTE,0,MPI_COMM_WORLD));
 check(b+32,n,0,seq);bc_guard(b,n);
}
static int broadcast_test(const char *test,int rank,int p,int n,int w,int it){
 if((p!=2&&p!=4&&p!=8)||n<1||n>65536||w<0||it<1)return 2;
#ifdef SECURE_MPI
 init_crypto();
#endif
 unsigned char *b=malloc((size_t)n+64);if(!b)MPI_Abort(MPI_COMM_WORLD,3);
 memset(b,0xa5,(size_t)n+64);
 for(int j=0;j<8;j++)bc_checked(b,n,rank,j);
 ck(MPI_Barrier(MPI_COMM_WORLD));
 if(!strcmp(test,"bcverify")){
  if(!rank)printf("EMBS_PASS,%d\n",n);
 }else{
  bc_prepare(b+32,n,rank,9);
  for(int j=0;j<w;j++)ck(BCAST(b+32,n,MPI_BYTE,0,MPI_COMM_WORLD));
  bc_prepare(b+32,n,rank,10);
  ck(MPI_Barrier(MPI_COMM_WORLD));
  double t=MPI_Wtime();
  for(int j=0;j<it;j++)ck(BCAST(b+32,n,MPI_BYTE,0,MPI_COMM_WORLD));
  double elapsed=MPI_Wtime()-t,maxelapsed=0;
  ck(MPI_Reduce(&elapsed,&maxelapsed,1,MPI_DOUBLE,MPI_MAX,0,MPI_COMM_WORLD));
  check(b+32,n,0,10);bc_guard(b,n);
  bc_checked(b,n,rank,11);
  ck(MPI_Barrier(MPI_COMM_WORLD));
  /* Logical delivered bytes, not physical network bandwidth. */
  if(!rank)printf("EMBS_RESULT,broadcast,%d,%d,%d,%.9f,%.6f,%.6f\n",p,n,it,maxelapsed,maxelapsed*1e6/it,(double)(p-1)*n*it/maxelapsed/1e6);
 }
 free(b);return 0;
}
#endif
#ifdef ENABLE_ALLGATHER
#ifdef SECURE_MPI
#define ALLGATHER MPI_SEC_Allgather
#else
#define ALLGATHER MPI_Allgather
#endif
static void ag_guard(unsigned char *b,int n){
 for(int i=0;i<32;i++)if(b[i]!=0xa5||b[n+32+i]!=0xa5){
  fprintf(stderr,"DATA MISMATCH allgather guard\n");MPI_Abort(MPI_COMM_WORLD,5);
 }
}
static void ag_prepare(unsigned char *s,unsigned char *r,int n,int p,int rank,int seq){
 fill(s,n,rank,seq);
 for(int q=0;q<p;q++)for(int i=0;i<n;i++)r[q*n+i]=(unsigned char)~pat(i,q,seq);
}
static void ag_check(unsigned char *s,unsigned char *r,int n,int p,int rank,int seq){
 check(s,n,rank,seq);
 for(int q=0;q<p;q++)check(r+q*n,n,q,seq);
 ag_guard(s-32,n);ag_guard(r-32,p*n);
}
static int allgather_test(const char *test,int rank,int p,int n,int w,int it){
 if((p!=2&&p!=4&&p!=8)||n<1||n>65536||w<0||it<1)return 2;
#ifdef SECURE_MPI
 init_crypto();
#endif
 unsigned char *sb=malloc((size_t)n+64),*rb=malloc((size_t)p*n+64);
 if(!sb||!rb)MPI_Abort(MPI_COMM_WORLD,3);
 memset(sb,0xa5,(size_t)n+64);memset(rb,0xa5,(size_t)p*n+64);
 unsigned char *s=sb+32,*r=rb+32;
 for(int j=0;j<8;j++){
  ag_prepare(s,r,n,p,rank,j);
  ck(ALLGATHER(s,n,MPI_BYTE,r,n,MPI_BYTE,MPI_COMM_WORLD));
  ag_check(s,r,n,p,rank,j);
 }
 ck(MPI_Barrier(MPI_COMM_WORLD));
 if(!strcmp(test,"agverify")){
  if(!rank)printf("EMBS_PASS,%d\n",n);
 }else{
  ag_prepare(s,r,n,p,rank,9);
  for(int j=0;j<w;j++)ck(ALLGATHER(s,n,MPI_BYTE,r,n,MPI_BYTE,MPI_COMM_WORLD));
  ag_prepare(s,r,n,p,rank,10);
  ck(MPI_Barrier(MPI_COMM_WORLD));
  double t=MPI_Wtime();
  for(int j=0;j<it;j++)ck(ALLGATHER(s,n,MPI_BYTE,r,n,MPI_BYTE,MPI_COMM_WORLD));
  double elapsed=MPI_Wtime()-t,maxelapsed=0;
  ck(MPI_Reduce(&elapsed,&maxelapsed,1,MPI_DOUBLE,MPI_MAX,0,MPI_COMM_WORLD));
  ag_check(s,r,n,p,rank,10);
  ag_prepare(s,r,n,p,rank,11);
  ck(ALLGATHER(s,n,MPI_BYTE,r,n,MPI_BYTE,MPI_COMM_WORLD));
  ag_check(s,r,n,p,rank,11);
  ck(MPI_Barrier(MPI_COMM_WORLD));
  if(!rank)printf("EMBS_RESULT,allgather,%d,%d,%d,%.9f,%.6f,%.6f\n",p,n,it,maxelapsed,maxelapsed*1e6/it,(double)p*(p-1)*n*it/maxelapsed/1e6);
 }
 free(sb);free(rb);return 0;
}
#endif
#ifdef ENABLE_ALLTOALL
#ifdef SECURE_MPI
#define ALLTOALL MPI_SEC_Alltoall
#else
#define ALLTOALL MPI_Alltoall
#endif
static void at_guard(unsigned char *b,int n){
 for(int i=0;i<32;i++)if(b[i]!=0xa5||b[n+32+i]!=0xa5){
  fprintf(stderr,"DATA MISMATCH alltoall guard\n");MPI_Abort(MPI_COMM_WORLD,5);
 }
}
static void at_prepare(unsigned char *s,unsigned char *r,int n,int p,int rank,int seq){
 for(int q=0;q<p;q++)for(int i=0;i<n;i++){
  s[q*n+i]=pat(i,rank,seq+q*19);
  r[q*n+i]=(unsigned char)~pat(i,q,seq+rank*19);
 }
}
static void at_check(unsigned char *s,unsigned char *r,int n,int p,int rank,int seq){
 for(int q=0;q<p;q++){
  check(s+q*n,n,rank,seq+q*19);
  check(r+q*n,n,q,seq+rank*19);
 }
 at_guard(s-32,p*n);at_guard(r-32,p*n);
}
static int alltoall_test(const char *test,int rank,int p,int n,int w,int it){
 if((p!=2&&p!=4&&p!=8)||n<1||n>65536||w<0||it<1)return 2;
#ifdef SECURE_MPI
 init_crypto();
#endif
 unsigned char *sb=malloc((size_t)p*n+64),*rb=malloc((size_t)p*n+64);
 if(!sb||!rb)MPI_Abort(MPI_COMM_WORLD,3);
 memset(sb,0xa5,(size_t)p*n+64);memset(rb,0xa5,(size_t)p*n+64);
 unsigned char *s=sb+32,*r=rb+32;
 for(int j=0;j<8;j++){
  at_prepare(s,r,n,p,rank,j);
  ck(ALLTOALL(s,n,MPI_BYTE,r,n,MPI_BYTE,MPI_COMM_WORLD));
  at_check(s,r,n,p,rank,j);
 }
 ck(MPI_Barrier(MPI_COMM_WORLD));
 if(!strcmp(test,"atverify")){
  if(!rank)printf("EMBS_PASS,%d\n",n);
 }else{
  at_prepare(s,r,n,p,rank,9);
  for(int j=0;j<w;j++)ck(ALLTOALL(s,n,MPI_BYTE,r,n,MPI_BYTE,MPI_COMM_WORLD));
  at_prepare(s,r,n,p,rank,10);
  ck(MPI_Barrier(MPI_COMM_WORLD));
  double t=MPI_Wtime();
  for(int j=0;j<it;j++)ck(ALLTOALL(s,n,MPI_BYTE,r,n,MPI_BYTE,MPI_COMM_WORLD));
  double elapsed=MPI_Wtime()-t,maxelapsed=0;
  ck(MPI_Reduce(&elapsed,&maxelapsed,1,MPI_DOUBLE,MPI_MAX,0,MPI_COMM_WORLD));
  at_check(s,r,n,p,rank,10);
  at_prepare(s,r,n,p,rank,11);
  ck(ALLTOALL(s,n,MPI_BYTE,r,n,MPI_BYTE,MPI_COMM_WORLD));
  at_check(s,r,n,p,rank,11);
  ck(MPI_Barrier(MPI_COMM_WORLD));
  if(!rank)printf("EMBS_RESULT,alltoall,%d,%d,%d,%.9f,%.6f,%.6f\n",p,n,it,maxelapsed,maxelapsed*1e6/it,(double)p*(p-1)*n*it/maxelapsed/1e6);
 }
 free(sb);free(rb);return 0;
}
#endif
#ifdef ENABLE_ALLTOALLV
#ifdef SECURE_MPI
#define ALLTOALLV MPI_SEC_Alltoallv
#else
#define ALLTOALLV MPI_Alltoallv
#endif
/* Positive, asymmetric counts; n is the maximum per destination.
 * Cyclic distance gives each rank one of each size; n=1 necessarily uniform.
 * 16-byte gaps in both buffers detect writes outside individual blocks. */
static int av_count(int src,int dst,int p,int n){
 return 1+(int)(((long long)(n-1)*((dst-src+p)%p))/(p-1));
}
static void av_guard(unsigned char *b,int n){
 for(int i=0;i<16;i++)if(b[i]!=0xa5||b[n+16+i]!=0xa5){
  fprintf(stderr,"DATA MISMATCH alltoallv guard\n");MPI_Abort(MPI_COMM_WORLD,5);
 }
}
static void av_prepare(unsigned char *s,unsigned char *r,int p,int rank,int seq,const int *sc,const int *sd,const int *rc,const int *rd,int sn,int rn){
 memset(s,0xa5,sn);memset(r,0xa5,rn);
 for(int q=0;q<p;q++){
  fill(s+sd[q],sc[q],rank,seq+q*19);
  for(int i=0;i<rc[q];i++)r[rd[q]+i]=(unsigned char)~pat(i,q,seq+rank*19);
 }
}
static void av_check(unsigned char *s,unsigned char *r,int p,int rank,int seq,const int *sc,const int *sd,const int *rc,const int *rd,int sn,int rn){
 for(int q=0;q<p;q++){
  check(s+sd[q],sc[q],rank,seq+q*19);
  check(r+rd[q],rc[q],q,seq+rank*19);
  for(int i=0;i<16;i++)if(s[sd[q]+sc[q]+i]!=0xa5||r[rd[q]+rc[q]+i]!=0xa5){
   fprintf(stderr,"DATA MISMATCH alltoallv gap\n");MPI_Abort(MPI_COMM_WORLD,5);
  }
 }
 av_guard(s-16,sn);av_guard(r-16,rn);
}
static int alltoallv_test(const char *test,int rank,int p,int n,int w,int it){
 if((p!=2&&p!=4&&p!=8)||n<1||n>65536||w<0||it<1)return 2;
#ifdef SECURE_MPI
 init_crypto();
#endif
 int sc[8],sd[8],rc[8],rd[8],sn=0,rn=0,remote=0,actual[8];
 for(int q=0;q<p;q++){
  sc[q]=av_count(rank,q,p,n);rc[q]=av_count(q,rank,p,n);
  sd[q]=sn;rd[q]=rn;sn+=sc[q]+16;rn+=rc[q]+16;
  if(q!=rank)remote+=sc[q];
 }
 ck(MPI_Alltoall(sc,1,MPI_INT,actual,1,MPI_INT,MPI_COMM_WORLD));
 for(int q=0;q<p;q++)if(actual[q]!=rc[q])MPI_Abort(MPI_COMM_WORLD,6);
 int total=0;ck(MPI_Allreduce(&remote,&total,1,MPI_INT,MPI_SUM,MPI_COMM_WORLD));
 unsigned char *sb=malloc((size_t)sn+32),*rb=malloc((size_t)rn+32);
 if(!sb||!rb)MPI_Abort(MPI_COMM_WORLD,3);
 memset(sb,0xa5,(size_t)sn+32);memset(rb,0xa5,(size_t)rn+32);
 unsigned char *s=sb+16,*r=rb+16;
 for(int j=0;j<8;j++){
  av_prepare(s,r,p,rank,j,sc,sd,rc,rd,sn,rn);
  ck(ALLTOALLV(s,sc,sd,MPI_BYTE,r,rc,rd,MPI_BYTE,MPI_COMM_WORLD));
  av_check(s,r,p,rank,j,sc,sd,rc,rd,sn,rn);
 }
 ck(MPI_Barrier(MPI_COMM_WORLD));
 if(!strcmp(test,"avverify")){
  if(!rank)printf("EMBS_PASS,%d\n",n);
 }else{
  av_prepare(s,r,p,rank,9,sc,sd,rc,rd,sn,rn);
  for(int j=0;j<w;j++)ck(ALLTOALLV(s,sc,sd,MPI_BYTE,r,rc,rd,MPI_BYTE,MPI_COMM_WORLD));
  av_prepare(s,r,p,rank,10,sc,sd,rc,rd,sn,rn);
  ck(MPI_Barrier(MPI_COMM_WORLD));
  double t=MPI_Wtime();
  for(int j=0;j<it;j++)ck(ALLTOALLV(s,sc,sd,MPI_BYTE,r,rc,rd,MPI_BYTE,MPI_COMM_WORLD));
  double elapsed=MPI_Wtime()-t,maxelapsed=0;
  ck(MPI_Reduce(&elapsed,&maxelapsed,1,MPI_DOUBLE,MPI_MAX,0,MPI_COMM_WORLD));
  av_check(s,r,p,rank,10,sc,sd,rc,rd,sn,rn);
  av_prepare(s,r,p,rank,11,sc,sd,rc,rd,sn,rn);
  ck(ALLTOALLV(s,sc,sd,MPI_BYTE,r,rc,rd,MPI_BYTE,MPI_COMM_WORLD));
  av_check(s,r,p,rank,11,sc,sd,rc,rd,sn,rn);
  ck(MPI_Barrier(MPI_COMM_WORLD));
  if(!rank)printf("EMBS_RESULT,alltoallv,%d,%d,%d,%.9f,%.6f,%.6f\n",p,n,it,maxelapsed,maxelapsed*1e6/it,(double)total*it/maxelapsed/1e6);
 }
 free(sb);free(rb);return 0;
}
#endif
int main(int argc,char **argv){
 int rank,p,n,w,it,peer;double t,elapsed,maxelapsed;
 MPI_Init(&argc,&argv);MPI_Comm_rank(MPI_COMM_WORLD,&rank);MPI_Comm_size(MPI_COMM_WORLD,&p);
 if(argc!=5){if(!rank)fprintf(stderr,"usage: embs verify|pingpong|bandwidth|multipair bytes warmups iterations\n");MPI_Finalize();return 1;}
 const char *test=argv[1];n=atoi(argv[2]);w=atoi(argv[3]);it=atoi(argv[4]);
#ifdef ENABLE_NONBLOCKING
 if(!strcmp(test,"nonblocking")||!strcmp(test,"nbverify")){
  int rc=nonblocking(test,rank,p,n,w,it);MPI_Finalize();return rc;
 }
#endif
#ifdef ENABLE_BROADCAST
 if(!strcmp(test,"broadcast")||!strcmp(test,"bcverify")){
  int rc=broadcast_test(test,rank,p,n,w,it);MPI_Finalize();return rc;
 }
#endif
#ifdef ENABLE_ALLGATHER
 if(!strcmp(test,"allgather")||!strcmp(test,"agverify")){
  int rc=allgather_test(test,rank,p,n,w,it);MPI_Finalize();return rc;
 }
#endif
#ifdef ENABLE_ALLTOALL
 if(!strcmp(test,"alltoall")||!strcmp(test,"atverify")){
  int rc=alltoall_test(test,rank,p,n,w,it);MPI_Finalize();return rc;
 }
#endif
#ifdef ENABLE_ALLTOALLV
 if(!strcmp(test,"alltoallv")||!strcmp(test,"avverify")){
  int rc=alltoallv_test(test,rank,p,n,w,it);MPI_Finalize();return rc;
 }
#endif
#ifdef ENABLE_WAIT
 if(!strcmp(test,"wait")||!strcmp(test,"wtverify")){
  int rc=wait_test(test,rank,p,n,w,it);MPI_Finalize();return rc;
 }
#endif
 int verify=!strcmp(test,"verify"),bw=!strcmp(test,"bandwidth"),multi=!strcmp(test,"multipair");
 if((!verify&&!bw&&!multi&&strcmp(test,"pingpong"))||n<1||n>1048576||w<0||it<1||p<2||p%2||(!multi&&p!=2)){MPI_Finalize();return 2;}
 peer=rank^1;
#ifdef SECURE_MPI
 init_crypto();
#endif
 unsigned char *s=malloc(n),*r=malloc(n);if(!s||!r)MPI_Abort(MPI_COMM_WORLD,3);
 for(int j=0;j<3;j++){fill(s,n,rank,j);memset(r,0,n);exchange(rank,peer,s,r,n);check(r,n,peer,j);}
 ck(MPI_Barrier(MPI_COMM_WORLD));
 if(verify){if(!rank)printf("EMBS_PASS,%d\n",n);free(s);free(r);MPI_Finalize();return 0;}
 fill(s,n,rank,7);MPI_Status st;
 for(int phase=0;phase<2;phase++){
  int loops=phase?it:w;ck(MPI_Barrier(MPI_COMM_WORLD));t=MPI_Wtime();
  for(int j=0;j<loops;j++){
   if(bw){if(!rank)ck(SEND(s,n,MPI_BYTE,1,10,MPI_COMM_WORLD));else ck(RECV(r,n,MPI_BYTE,0,10,MPI_COMM_WORLD,&st));}
   else exchange(rank,peer,s,r,n);
  }
  if(bw){int ack=1;if(rank)ck(MPI_Send(&ack,1,MPI_INT,0,12,MPI_COMM_WORLD));else ck(MPI_Recv(&ack,1,MPI_INT,1,12,MPI_COMM_WORLD,&st));}
  elapsed=MPI_Wtime()-t;
 }
 ck(MPI_Reduce(&elapsed,&maxelapsed,1,MPI_DOUBLE,MPI_MAX,0,MPI_COMM_WORLD));
 if(!bw||rank)check(r,n,peer,7);
 fill(s,n,rank,9);exchange(rank,peer,s,r,n);check(r,n,peer,9);
 ck(MPI_Barrier(MPI_COMM_WORLD));
 if(!rank){double msgs=(double)it*(bw?1:p);printf("EMBS_RESULT,%s,%d,%d,%d,%.9f,%.6f,%.6f\n",test,p,n,it,maxelapsed,maxelapsed*1e6/(it*(bw?1:2)),msgs*n/maxelapsed/1e6);}
 free(s);free(r);MPI_Finalize();return 0;
}
