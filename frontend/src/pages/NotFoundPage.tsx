import { Link } from 'react-router-dom'
import { ArrowLeft, Compass } from 'lucide-react'
import { PageHeader } from '../components/common/UI'
export default function NotFoundPage() { return <div className="page-stack"><PageHeader eyebrow="404 · PAGE NOT FOUND" title="This route is outside the study area." subtitle="Return to the verified UGI dashboard to continue exploring." /><Link className="button button-primary" to="/"><ArrowLeft size={16} /> Back to overview</Link><div className="not-found-icon"><Compass size={48} /></div></div> }
