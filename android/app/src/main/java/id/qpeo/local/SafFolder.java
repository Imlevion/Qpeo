package id.qpeo.local;

import android.content.*;
import android.database.Cursor;
import android.net.Uri;
import android.provider.DocumentsContract;
import android.provider.DocumentsContract.Document;
import android.util.Base64;
import android.webkit.MimeTypeMap;
import org.json.*;
import java.io.*;
import java.util.*;

/** Exactly one user-granted local document tree; no broad storage access. */
public final class SafFolder {
    private final ContentResolver resolver;
    private final File cache, drafts;
    private final Uri tree;
    private final String root;
    private static final String[] COLS={Document.COLUMN_DOCUMENT_ID,Document.COLUMN_DISPLAY_NAME,Document.COLUMN_MIME_TYPE,Document.COLUMN_SIZE};
    public SafFolder(Context context,String uri) {
        tree=Uri.parse(uri);
        if (!"content".equals(tree.getScheme()) || !"com.android.externalstorage.documents".equals(tree.getAuthority()) ||
                !DocumentsContract.isTreeUri(tree)) throw new IllegalArgumentException("Pilih folder penyimpanan lokal HP");
        root=DocumentsContract.getTreeDocumentId(tree);
        if(root.endsWith(":")||root.matches("(?i)^[^:]+:Android(?:/.*)?$")) throw new IllegalArgumentException("Pilih folder proyek tertentu, bukan root atau folder Android");
        resolver=context.getContentResolver();cache=context.getCacheDir();drafts=new File(context.getFilesDir(),"home/.qpeo-local/workspace-drafts");
        boolean granted=false;
        for(UriPermission p:resolver.getPersistedUriPermissions())
            if(p.getUri().equals(tree)&&p.isReadPermission()&&p.isWritePermission()) granted=true;
        if(!granted) throw new SecurityException("Izin folder belum diberikan");
    }
    // Local owner only. Copy all files, including binary assets, before deleting a SAF tree.
    public void snapshotProject(String destination)throws Exception{
        File target=new File(destination).getCanonicalFile();
        File trash=new File(drafts.getParentFile(),"project-trash").getCanonicalFile();
        if(!target.getParentFile().equals(trash)||!target.getName().matches("[0-9a-f]{32}")||!target.mkdir())
            throw new IOException("Invalid recovery destination");
        snapshotDirectory(root,target,0,new HashSet<String>());
    }
    private void snapshotDirectory(String id,File dir,int depth,Set<String> seen)throws Exception{
        if(depth>80||!seen.add(id))throw new IOException("Invalid folder hierarchy");
        for(Entry e:children(id)){
            if(e.name==null||e.name.isEmpty()||e.name.equals(".")||e.name.equals("..")||e.name.contains("/")||
               !e.id.startsWith(root+"/"))throw new IOException("Unsafe document path");
            File dest=new File(dir,e.name);
            if(e.dir()){
                if(!dest.mkdir())throw new IOException("Duplicate directory");
                snapshotDirectory(e.id,dest,depth+1,seen);
            }else{
                if(e.size<0||dir.getUsableSpace()-67108864L<e.size||!dest.createNewFile())
                    throw new IOException("Insufficient space or ambiguous file");
                try(InputStream in=resolver.openInputStream(doc(e.id));FileOutputStream out=new FileOutputStream(dest)){
                    if(in==null)throw new IOException("Unreadable document");
                    byte[] buf=new byte[65536];long total=0;
                    for(int n;(n=in.read(buf))!=-1;){
                        total+=n;if(total>e.size)throw new IOException("Document changed");out.write(buf,0,n);
                    }
                    out.getFD().sync();
                    if(total!=e.size||dest.length()!=total)throw new IOException("Incomplete recovery copy");
                }
            }
        }
    }
    /** Explicit local UI confirmation only. Never remove a storage root or standard shared directory. */
    public boolean deleteProject() throws Exception {
        String path=root.substring(root.indexOf(':')+1);
        if(path.isEmpty()||path.matches("(?i)^(Android|Download|Downloads|Documents|DCIM|Pictures|Movies|Music|Alarms|Notifications|Ringtones|Podcasts|Recordings|Audiobooks)$"))
            throw new SecurityException("Choose a specific project folder, not a shared storage directory.");
        try(Cursor c=resolver.query(doc(root),new String[]{Document.COLUMN_MIME_TYPE,Document.COLUMN_FLAGS},null,null,null)){
            if(c==null||!c.moveToFirst()||!Document.MIME_TYPE_DIR.equals(c.getString(0))||(c.getLong(1)&Document.FLAG_SUPPORTS_DELETE)==0)
                throw new IOException("This folder does not support deletion.");
        }
        return DocumentsContract.deleteDocument(resolver,doc(root));
    }
    private Uri doc(String id){return DocumentsContract.buildDocumentUriUsingTree(tree,id);}
    private static final class Entry {
        final String id,name,mime; final long size;
        Entry(Cursor c){id=c.getString(0);name=c.getString(1);mime=c.getString(2);size=c.isNull(3)?-1:c.getLong(3);}
        boolean dir(){return Document.MIME_TYPE_DIR.equals(mime);}
    }
    private List<Entry> children(String id) throws IOException {
        List<Entry> list=new ArrayList<>();
        try(Cursor c=resolver.query(DocumentsContract.buildChildDocumentsUriUsingTree(tree,id),COLS,null,null,null)){
            if(c==null)throw new IOException("Folder tidak dapat dibaca");
            while(c.moveToNext()){
                if(list.size()>=10000)throw new IOException("Folder terlalu besar; pilih proyek lebih spesifik");
                list.add(new Entry(c));
            }
        }
        return list;
    }
    private Entry child(String id,String name) throws IOException {
        Entry found=null;
        for(Entry e:children(id))if(e.name.equals(name)){
            if(found!=null)throw new IOException("Nama file duplikat");
            found=e;
        }
        return found;
    }
    private String[] parts(String path)throws IOException{
        if(path.isEmpty()||path.length()>240||path.contains("\\")||path.startsWith("/"))throw new IOException("Path tidak valid");
        String[] parts=path.split("/",-1);
        for(String p:parts)if(p.isEmpty()||p.startsWith(".")||p.equals("..")||p.indexOf('\0')>=0)throw new IOException("Path tidak valid");
        return parts;
    }
    private String directory(String path,boolean create)throws Exception{
        String id=root;if(path.isEmpty())return id;
        for(String part:parts(path)){
            Entry e=child(id,part);
            if(e==null){
                if(!create)return null;
                Uri made=DocumentsContract.createDocument(resolver,doc(id),Document.MIME_TYPE_DIR,part);
                if(made==null)throw new IOException("Tidak bisa membuat subfolder");
                e=child(id,part);
                if(e==null||!e.id.equals(DocumentsContract.getDocumentId(made)))throw new IOException("Nama subfolder berubah");
            }
            if(!e.dir())throw new IOException("Folder bentrok dengan file");
            id=e.id;
        }
        return id;
    }
    public String list(String path)throws Exception{
        String id=directory(path,false);if(id==null)throw new IOException("Folder tidak ditemukan");
        JSONArray rows=new JSONArray();
        for(Entry e:children(id))rows.put(new JSONObject().put("name",e.name).put("dir",e.dir()).put("size",e.size));
        return rows.toString();
    }
    private Entry file(String path)throws Exception{
        String[] p=parts(path);int n=path.lastIndexOf('/');String id=directory(n<0?"":path.substring(0,n),false);
        return id==null?null:child(id,p[p.length-1]);
    }
    private byte[] readEntry(Entry e)throws IOException{
        if(e.dir())throw new IOException("Bukan file");
        try(InputStream in=resolver.openInputStream(doc(e.id));ByteArrayOutputStream out=new ByteArrayOutputStream()){
            if(in==null)throw new IOException("File tidak dapat dibaca");
            byte[] b=new byte[65536];int n,total=0;
            while((n=in.read(b))!=-1){total+=n;if(total>1048576)throw new IOException("File terlalu besar");out.write(b,0,n);}
            return out.toByteArray();
        }
    }
    public String read(String path)throws Exception{
        Entry e=file(path);return e==null?null:Base64.encodeToString(readEntry(e),Base64.NO_WRAP);
    }
    /** Copy a specifically selected project asset into Qpeo's private ephemeral viewport cache. */
    public void copyAsset(String path,String output,int limit)throws Exception{
        if(limit<1||limit>128*1024*1024)throw new IOException("Invalid asset limit");
        File dest=new File(output).getCanonicalFile(),cacheDir=cache.getCanonicalFile();
        String prefix=cacheDir.getPath()+File.separator+"qpeo-viewport-assets-";
        if(!dest.getPath().startsWith(prefix)||dest.exists()||!dest.getParentFile().isDirectory())throw new IOException("Invalid asset destination");
        Entry e=file(path);if(e==null||e.dir())throw new IOException("Asset not found");
        try(InputStream in=resolver.openInputStream(doc(e.id));OutputStream out=new FileOutputStream(dest)){
            if(in==null)throw new IOException("Asset not readable");
            byte[] b=new byte[65536];int n,total=0;
            while((n=in.read(b))!=-1){total+=n;if(total>limit)throw new IOException("Asset exceeds budget");out.write(b,0,n);}
        }catch(Exception ex){dest.delete();throw ex;}
    }
    /** Local UI-approved create-only artifact commit. Source is from the project's private vault. */
    public void writeArtifact(String path,String source,String expectedHash,int size)throws Exception{
        if(!path.startsWith("artifacts/")||size<1||size>128*1024*1024||!expectedHash.matches("[a-f0-9]{64}"))throw new IOException("Invalid artifact");
        File src=new File(source).getCanonicalFile();String prefix=cache.getCanonicalPath()+File.separator+"qpeo-panel-";
        if(!(src.getPath().startsWith(prefix)||src.getPath().startsWith(drafts.getCanonicalPath()+File.separator))||!src.getPath().contains(File.separator+"artifact-vault"+File.separator)||!src.isFile()||src.length()!=size||!RuntimeArtifactIO.hash(src).equals(expectedHash))throw new IOException("Artifact changed");
        if(file(path)!=null)throw new IOException("Artifact destination already exists; no overwrite");
        int cut=path.lastIndexOf('/');String id=directory(path.substring(0,cut),true),name=path.substring(cut+1);
        if(child(id,name)!=null)throw new IOException("Destination already exists");
        int dot=name.lastIndexOf('.');String mime=dot<0?null:MimeTypeMap.getSingleton().getMimeTypeFromExtension(name.substring(dot+1).toLowerCase(Locale.ROOT));
        Uri made=DocumentsContract.createDocument(resolver,doc(id),mime==null?"application/octet-stream":mime,name);
        if(made==null)throw new IOException("Unable to create artifact");
        try{
            Entry e=child(id,name);
            if(e==null){Uri renamed=DocumentsContract.renameDocument(resolver,made,name);if(renamed!=null)made=renamed;e=child(id,name);}
            if(e==null||!e.id.equals(DocumentsContract.getDocumentId(made)))throw new IOException("Artifact filename changed");
            try(InputStream in=new FileInputStream(src);OutputStream out=resolver.openOutputStream(doc(e.id),"rwt")){
                if(out==null)throw new IOException("Cannot write artifact");byte[] b=new byte[65536];int n;while((n=in.read(b))!=-1)out.write(b,0,n);
            }
            java.security.MessageDigest md=java.security.MessageDigest.getInstance("SHA-256");int total=0;
            try(InputStream in=resolver.openInputStream(doc(e.id))){if(in==null)throw new IOException("Cannot verify artifact");byte[] b=new byte[65536];int n;while((n=in.read(b))!=-1){total+=n;if(total>size)throw new IOException("Size changed");md.update(b,0,n);}}
            StringBuilder h=new StringBuilder();for(byte b:md.digest())h.append(String.format(Locale.ROOT,"%02x",b&255));
            if(total!=size||!h.toString().equals(expectedHash))throw new IOException("Artifact write verification failed");
        }catch(Exception ex){try{DocumentsContract.deleteDocument(resolver,made);}catch(Exception ignored){}throw ex;}
    }
    public void write(String path,String encoded,String expected)throws Exception{
        // Before modifying, compare the exact expected revision again.
        Entry e=file(path);
        if(!Objects.equals(expected,e==null?null:Base64.encodeToString(readEntry(e),Base64.NO_WRAP)))
            throw new IOException("File asli berubah: "+path);
        byte[] bytes=Base64.decode(encoded,Base64.NO_WRAP);
        if(bytes.length>1048576)throw new IOException("File terlalu besar");
        if(e==null){
            int cut=path.lastIndexOf('/');String id=directory(cut<0?"":path.substring(0,cut),true);
            String name=path.substring(cut+1);
            if(child(id,name)!=null)throw new IOException("File baru sudah ada");
            int dot=name.lastIndexOf('.');
            String mime=dot<0?null:MimeTypeMap.getSingleton().getMimeTypeFromExtension(name.substring(dot+1).toLowerCase(Locale.ROOT));
            Uri made=DocumentsContract.createDocument(resolver,doc(id),mime==null?"application/octet-stream":mime,name);
            if(made==null)throw new IOException("File baru tidak dapat dibuat");
            e=child(id,name);
            if(e==null){
                // Some providers append a MIME-derived extension. Only rename the newly created document.
                Uri renamed=DocumentsContract.renameDocument(resolver,made,name);
                if(renamed!=null)made=renamed;
                e=child(id,name);
            }
            if(e==null||!e.id.equals(DocumentsContract.getDocumentId(made)))throw new IOException("Nama file berubah");
        }
        try(OutputStream out=resolver.openOutputStream(doc(e.id),"rwt")){
            if(out==null)throw new IOException("File tidak dapat ditulis");out.write(bytes);out.flush();
        }
        if(!Arrays.equals(bytes,readEntry(e)))throw new IOException("Verifikasi file gagal: "+path);
    }
    public void deleteCreated(String path,String expected)throws Exception{
        Entry e=file(path);
        if(e==null||!Objects.equals(expected,Base64.encodeToString(readEntry(e),Base64.NO_WRAP)))throw new IOException("File berubah; rollback dibatalkan");
        if(!DocumentsContract.deleteDocument(resolver,doc(e.id))||file(path)!=null)throw new IOException("Rollback gagal");
    }
    public String label(){int i=root.lastIndexOf('/');return i>=0?root.substring(i+1):root.substring(root.indexOf(':')+1);}
}
