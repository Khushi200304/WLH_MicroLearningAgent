import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { uploadFiles } from '../../api';
import { formatSessionLabel } from '../../utils/sessionLabel';

export default function TranscriptUpload() {
  const [transcriptFiles, setTranscriptFiles] = useState([]);
  const [pptFiles, setPptFiles] = useState([]);
  const [uploading, setUploading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const navigate = useNavigate();

  const handleTranscriptFiles = (e) => {
    setTranscriptFiles(Array.from(e.target.files || []));
    setError('');
  };

  const handlePptFiles = (e) => {
    setPptFiles(Array.from(e.target.files || []));
    setError('');
  };

  const handleUpload = async () => {
    if (!transcriptFiles.length && !pptFiles.length) {
      setError('Select at least one .docx or .pptx file');
      return;
    }
    setUploading(true);
    setError('');
    try {
      const res = await uploadFiles(transcriptFiles, pptFiles);
      setResult(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="fade-up">
      <div className="page-header">
        <div>
          <h2>Upload Transcripts & Presentations</h2>
          <p className="page-subtitle">Upload WLH DOCX and PPTX files to create a new session</p>
        </div>
      </div>

      <div className="page-body flex-col gap-16">
        {error && <div className="alert alert-error">{error}</div>}

        {result ? (
          <div className="card">
            <div className="alert alert-success" style={{ marginBottom: 16 }}>
              Uploaded {result.files.length} file(s) successfully
            </div>
            <p className="text-sm text-muted" style={{ marginBottom: 8 }}>Session:</p>
            <p style={{ fontSize: 16, fontWeight: 600, marginBottom: 8 }}>
              {result.session_name || formatSessionLabel(result)}
            </p>
            <p className="text-sm text-muted" style={{ marginBottom: 16, fontFamily: 'monospace' }}>
              ID: {result.session_id}
            </p>
            <div className="flex gap-12">
              <button className="btn btn-primary" onClick={() => navigate('/admin/pipeline', { state: { sessionId: result.session_id } })}>
                Run Pipeline
              </button>
              <button className="btn btn-ghost" onClick={() => { setResult(null); setTranscriptFiles([]); setPptFiles([]); }}>
                Upload More
              </button>
            </div>
          </div>
        ) : (
          <div className="card upload-form">
            <div className="form-group">
              <label className="form-label">DOCX Transcript Files</label>
              <input
                type="file"
                accept=".docx"
                multiple
                className="form-input"
                onChange={handleTranscriptFiles}
              />
              {transcriptFiles.length > 0 && (
                <p className="text-sm text-muted" style={{ marginTop: 4 }}>
                  {transcriptFiles.map(f => f.name).join(', ')}
                </p>
              )}
            </div>

            <div className="form-group">
              <label className="form-label">PPTX Presentation Files</label>
              <input
                type="file"
                accept=".pptx"
                multiple
                className="form-input"
                onChange={handlePptFiles}
              />
              {pptFiles.length > 0 && (
                <p className="text-sm text-muted" style={{ marginTop: 4 }}>
                  {pptFiles.map(f => f.name).join(', ')}
                </p>
              )}
            </div>

            <button className="btn btn-primary btn-lg" onClick={handleUpload} disabled={uploading || (!transcriptFiles.length && !pptFiles.length)}>
              {uploading ? 'Uploading…' : 'Upload Files'}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
