import App from '../App';
import { ApiProvider } from '../api/provider';

export default function TestApp() {
  return <ApiProvider><App /></ApiProvider>;
}
