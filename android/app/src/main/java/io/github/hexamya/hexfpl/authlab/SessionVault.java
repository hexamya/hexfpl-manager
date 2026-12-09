package io.github.hexamya.hexfpl.authlab;

import android.content.Context;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.AtomicFile;
import java.io.File;
import java.io.FileOutputStream;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

final class SessionVault {
    private static final String ALIAS="hexfpl.authlab.state.v1";
    private final AtomicFile file;
    SessionVault(Context ctx){file=new AtomicFile(new File(ctx.getNoBackupFilesDir(),"session.enc"));}
    private SecretKey key(boolean create)throws Exception{
        KeyStore ks=KeyStore.getInstance("AndroidKeyStore");
        ks.load(null);
        if(ks.containsAlias(ALIAS))return (SecretKey)ks.getKey(ALIAS,null);
        if(!create)throw new IllegalStateException();
        KeyGenerator kg=KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES,"AndroidKeyStore");
        kg.init(new KeyGenParameterSpec.Builder(ALIAS,KeyProperties.PURPOSE_ENCRYPT|KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setKeySize(256).build());
        return kg.generateKey();
    }
    void save(String json)throws Exception{
        Cipher c=Cipher.getInstance("AES/GCM/NoPadding");
        c.init(Cipher.ENCRYPT_MODE,key(true));
        byte[] iv=c.getIV();
        byte[] encrypted=c.doFinal(json.getBytes(StandardCharsets.UTF_8));
        byte[] data=ByteBuffer.allocate(1+iv.length+encrypted.length).put((byte)iv.length).put(iv).put(encrypted).array();
        FileOutputStream out=file.startWrite();
        try{out.write(data);file.finishWrite(out);}catch(Exception e){file.failWrite(out);throw e;}
    }
    String load()throws Exception{
        if(!file.getBaseFile().exists())return null;
        byte[] bytes=file.readFully();
        if(bytes.length<30||bytes.length>131072)throw new IllegalStateException();
        ByteBuffer b=ByteBuffer.wrap(bytes);
        int n=b.get()&255;
        if(n!=12||b.remaining()<n+16)throw new IllegalStateException();
        byte[] iv=new byte[n];b.get(iv);
        byte[] encrypted=new byte[b.remaining()];b.get(encrypted);
        Cipher c=Cipher.getInstance("AES/GCM/NoPadding");
        c.init(Cipher.DECRYPT_MODE,key(false),new GCMParameterSpec(128,iv));
        return new String(c.doFinal(encrypted),StandardCharsets.UTF_8);
    }
    void clear(){file.delete();if(file.getBaseFile().exists())throw new IllegalStateException("Could not remove session");}
}
