import React from 'react';
import Button from './Button';

interface LoadMoreProps {
  shown: number;
  count: number;
  isLoading: boolean;
  onLoadMore: (() => void) | null;
}

const LoadMore: React.FC<LoadMoreProps> = ({ shown, count, isLoading, onLoadMore }) =>
  onLoadMore ? (
    <div className="flex flex-col items-center gap-2 text-sm text-muted-foreground">
      Showing {shown} of {count}
      <Button variant="outline" size="sm" onClick={onLoadMore} isLoading={isLoading}>Load more</Button>
    </div>
  ) : null;

export default LoadMore;
