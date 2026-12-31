import { api } from "../../api/client.js";

export default function UserMessage({ text, imageIds = [], previewUrls = [], pending = false }) {
  const srcs = previewUrls.length ? previewUrls : imageIds.map((id) => api.imageUrl(id));
  return (
    <li className={`msg msg-user${pending ? " is-pending" : ""}`}>
      <div className="bubble bubble-user">
        {srcs.length > 0 && (
          <div className={srcs.length > 1 ? "msg-photos" : ""}>
            {srcs.map((src, i) => <img key={src} className="msg-photo" src={src} alt={`Photo ${i + 1} you asked about`} />)}
          </div>
        )}
        <p>{text}</p>
      </div>
    </li>
  );
}
